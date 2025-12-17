import json
import requests
import socket
from pathlib import Path
from datetime import datetime
import os
import urllib3
import pymssql
import decimal
import uuid
import time
import math

# программа для получения данных необходимых для работы с API, данные выгружаются в папку requests_data_output

# Отключаем предупреждения SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Настройки прокси
PROXY_HOST = '192.168.1.2'
PROXY_PORT = 8080
PROXY_USER = 'kuzminiv'
PROXY_PASS = '12345678Q!'

# URL прокси
PROXY_URL = f"http://{PROXY_USER}:{PROXY_PASS}@{PROXY_HOST}:{PROXY_PORT}"

# Настройки SQL Server
SQL_SERVER = '192.168.1.224'
SQL_PORT = 1433
SQL_DATABASE = 'master'  # Программа будет автоматически искать правильную БД
SQL_USERNAME = 'kuzmin'
SQL_PASSWORD = '76543210'

# Папка для сохранения данных
OUTPUT_FOLDER = "/home/kuzminiv/EOGProjPyApi/AddingDataForChangeRequestsData/getDataFromAPI/outputData/requestsWithType"

# Максимальное количество файлов в одной папке
MAX_FILES_PER_FOLDER = 1000

def setup_proxy():
    """Настраиваем прокси для системы"""
    os.environ['HTTP_PROXY'] = PROXY_URL
    os.environ['HTTPS_PROXY'] = PROXY_URL
    os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
    
    print(f"Настроен прокси: {PROXY_HOST}:{PROXY_PORT}")
    print(f"Пользователь: {PROXY_USER}")

def test_proxy_connection():
    """Тестируем соединение через прокси"""
    try:
        test_url = 'http://httpbin.org/ip'
        response = requests.get(
            test_url,
            proxies={"http": PROXY_URL, "https": PROXY_URL},
            timeout=10,
            verify=False
        )
        
        print(f"Прокси работает! Ваш IP: {response.json()['origin']}")
        return True
        
    except Exception as e:
        print(f"Ошибка прокси: {e}")
        return False

# ========== ФУНКЦИИ ДЛЯ РАБОТЫ С БАЗОЙ ДАННЫХ ==========

def get_sql_connection(database=None):
    """Устанавливаем соединение с SQL Server используя pymssql"""
    try:
        conn = pymssql.connect(
            server=SQL_SERVER,
            port=SQL_PORT,
            user=SQL_USERNAME,
            password=SQL_PASSWORD,
            database=database or SQL_DATABASE,
            as_dict=True
        )
        return conn
        
    except pymssql.Error as e:
        print(f"Ошибка подключения к SQL Server: {e}")
        return None

def get_available_databases():
    """Получаем список доступных баз данных"""
    conn = get_sql_connection('master')
    if not conn:
        return []
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
        SELECT name 
        FROM sys.databases 
        WHERE state = 0 AND name NOT IN ('master', 'model', 'msdb', 'tempdb')
        ORDER BY name
        """)
        
        databases = [row['name'] for row in cursor.fetchall()]
        return databases
        
    except pymssql.Error as e:
        print(f"Ошибка получения списка БД: {e}")
        return []
    finally:
        conn.close()

def find_correct_database():
    """Находим базу данных, где есть нужные таблицы"""
    databases = get_available_databases()
    if not databases:
        print("Не удалось получить список баз данных")
        return None
    
    print("Поиск базы данных с нужными таблицами...")
    
    for db_name in databases:
        print(f"Проверяем базу данных: {db_name}...")
        conn = get_sql_connection(db_name)
        if not conn:
            continue
            
        try:
            cursor = conn.cursor()
            # Проверка наличия всех пяти таблиц
            cursor.execute("""
            SELECT TABLE_NAME 
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_NAME IN ('one_pg_limitations', 'one_pg_demand_exec', 'one_tn', 'one_demand', 'one_dem_type')
            """)
            
            tables = [row['TABLE_NAME'] for row in cursor.fetchall()]
            print(f"  Найдены таблицы: {tables}")
            
            if len(tables) == 5:  # Если найдены все пять таблиц
                print(f"✓ Найдена подходящая БД: {db_name}")
                return db_name
                
        except pymssql.Error as e:
            print(f"  Ошибка проверки БД {db_name}: {e}")
        finally:
            conn.close()
    
    print("Не найдена БД со всеми пятью таблицами, ищем БД с таблицей one_demand...")
    
    # Если все пять таблиц не были найдены, ищем хотя бы с основной
    for db_name in databases:
        conn = get_sql_connection(db_name)
        if not conn:
            continue
            
        try:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT TABLE_NAME 
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_NAME = 'one_demand'
            """)
            
            if cursor.fetchone():
                print(f"Найдена БД с таблицей one_demand: {db_name}")
                return db_name
                
        except pymssql.Error:
            continue
        finally:
            conn.close()
    
    return None

def get_single_demand_data(demand_id, database):
    """Получаем данные по одному demand_id"""
    conn = get_sql_connection(database)
    if not conn:
        return None
    
    try:
        cursor = conn.cursor()
        
        # Один большой запрос с JOIN всех таблиц с использованием правильных полей таблицы one_demand
        query = """
        SELECT 
            -- Данные из one_demand с типом из one_dem_type (используем правильные имена полей)
            d.id as demand_id,
            d.n1,
            d.n2,
            d.ogs,
            d.uf,
            d.fl_id,
            d.datesost,
            d.fil_add,
            d.fil_exec,
            d.type_comm,
            d.num_dem,
            d.ndog,
            d.datedog,
            d.nz,
            d.paytype,
            d.dem_type,
            dt.name_type as dem_type_name,
            dt.name_short as dem_type_short,
            d.addrob,
            d.prim,
            d.pay_client,
            d.price,
            d.no_delete,
            d.createdby,
            d.createtime,
            d.modifiedby,
            d.modifytime,
            d.source,
            d.id_currant_d,
            d.eog_num,
            d.notification_method,
            d.id_object,
            d.branch,
            
            -- Данные из one_pg_limitations
            lim.pir_planned_date,
            lim.smr_planned_date,
            lim.tu_notice_date,
            lim.tu_check_planned_date,
            lim.tu_check_fact_date,
            
            -- Данные из one_pg_demand_exec
            de_pir.w_end_fact as pir_fact_date,
            de_smr.w_end_fact as smr_fact_date,
            
            -- Данные из one_tn
            tn.date_act_signed
            
        FROM one_demand d
        
        -- LEFT JOIN для one_dem_type (для подстановки типа)
        LEFT JOIN one_dem_type dt ON d.dem_type = dt.id_type
        
        -- LEFT JOIN для остальных таблиц
        LEFT JOIN one_pg_limitations lim ON d.id = lim.demand_id
        LEFT JOIN one_pg_demand_exec de_pir ON 
            d.id = de_pir.demand_id 
            AND de_pir.type_ex = 2 
            AND de_pir.actual = 1 
            AND de_pir.is_inner = 0
        LEFT JOIN one_pg_demand_exec de_smr ON 
            d.id = de_smr.demand_id 
            AND de_smr.type_ex = 4 
            AND de_smr.actual = 1 
            AND de_smr.is_inner = 0
        LEFT JOIN one_tn tn ON 
            d.id = tn.demand_id 
            AND tn.p1314 = 0
            
        WHERE d.id = %s
        """
        
        print(f"Поиск данных для demand_id: {demand_id}...")
        cursor.execute(query, (demand_id,))
        result = cursor.fetchone()
        
        if result:
            print(f"Найдена запись для demand_id: {demand_id}")
        else:
            print(f"Запись для demand_id {demand_id} не найдена")
            
        return result
    
    except pymssql.Error as e:
        print(f"Ошибка выполнения SQL запроса: {e}")
        return None
    finally:
        conn.close()

def get_all_demands_data(database, limit=None):
    """Получаем все записи из таблицы one_demand"""
    conn = get_sql_connection(database)
    if not conn:
        return None
    
    try:
        cursor = conn.cursor()
        
        # Определяем количество записей в таблице
        count_query = "SELECT COUNT(*) as total FROM one_demand"
        cursor.execute(count_query)
        count_result = cursor.fetchone()
        total_records = count_result['total'] if count_result else 0
        
        print(f"Всего записей в таблице one_demand: {total_records}")
        
        if limit:
            print(f"Будет получено записей: {min(limit, total_records)}")
        
        # Получаем данные из one_demand с типами (только основные данные)
        base_query = """
        SELECT 
            d.id as demand_id,
            d.n1,
            d.n2,
            d.ogs,
            d.uf,
            d.fl_id,
            d.datesost,
            d.fil_add,
            d.fil_exec,
            d.type_comm,
            d.num_dem,
            d.ndog,
            d.datedog,
            d.nz,
            d.paytype,
            d.dem_type,
            dt.name_type as dem_type_name,
            dt.name_short as dem_type_short,
            d.addrob,
            d.prim,
            d.pay_client,
            d.price,
            d.no_delete,
            d.createdby,
            d.createtime,
            d.modifiedby,
            d.modifytime,
            d.source,
            d.id_currant_d,
            d.eog_num,
            d.notification_method,
            d.id_object,
            d.branch
        FROM one_demand d
        LEFT JOIN one_dem_type dt ON d.dem_type = dt.id_type
        """
        
        if limit:
            # Используем TOP для SQL Server
            base_query = f"SELECT TOP {limit}" + base_query[6:] + " ORDER BY d.id"
        else:
            base_query += " ORDER BY d.id"
        
        print("Выполняется получение данных из one_demand...")
        cursor.execute(base_query)
        
        results = []
        batch_size = 500  # Увеличиваем размер батча для больших данных
        processed = 0
        
        print("Получение основной информации...")
        while True:
            batch = cursor.fetchmany(batch_size)
            if not batch:
                break
                
            results.extend(batch)
            processed += len(batch)
            
            # Прогресс выполнения
            progress = (processed / min(limit, total_records) * 100) if limit else (processed / total_records * 100) if total_records > 0 else 0
            print(f"Получено записей: {processed}/{min(limit, total_records) if limit else total_records} ({progress:.1f}%)")
            
            # Если указан лимит и достигли его
            if limit and processed >= limit:
                break
        
        print(f"Всего получено записей: {len(results)}")
        return results
    
    except pymssql.Error as e:
        print(f"Ошибка выполнения SQL запроса: {e}")
        print(f"Ошибка детали: {str(e)}")
        return None
    finally:
        conn.close()

def convert_datetime(obj):
    """Конвертируем datetime объекты в строки для JSON"""
    if isinstance(obj, datetime):
        return obj.isoformat() if obj else None
    elif isinstance(obj, decimal.Decimal):
        return float(obj)
    elif isinstance(obj, uuid.UUID):
        return str(obj)
    elif isinstance(obj, bytes):
        return obj.decode('utf-8', errors='ignore')
    return obj

def get_folder_name_for_id(demand_id, max_files_per_folder=MAX_FILES_PER_FOLDER):
    """Определяем имя папки для ID записи"""
    # Вычисляем номер папки на основе ID
    folder_number = demand_id // max_files_per_folder
    folder_start = folder_number * max_files_per_folder
    folder_end = folder_start + max_files_per_folder - 1
    
    # Формируем имя папки
    folder_name = f"group_{folder_start:08d}_{folder_end:08d}"
    return folder_name

def save_single_to_json(data, demand_id):
    """Сохраняем данные одной записи в JSON файл"""
    try:
        # Создание папки если ее нет
        output_dir = Path(OUTPUT_FOLDER)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Формирование имени файла
        filename = output_dir / f"demand_{demand_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        # Подготовка данных для сохранения
        export_data = {
            "demand_id": demand_id,
            "database": data.get('database', ''),
            "export_date": datetime.now().isoformat(),
            "data": data
        }
        
        # Сохранение данных
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2, default=convert_datetime)
        
        print(f"Данные сохранены в файл: {filename}")
        return True
        
    except Exception as e:
        print(f"Ошибка сохранения в JSON: {e}")
        return False

def save_all_to_separate_files_grouped(data, database, max_files_per_folder=MAX_FILES_PER_FOLDER):
    """Сохраняем каждую запись в отдельный JSON файл, сгруппированный по папкам"""
    try:
        # Создание основной папки если ее нет
        output_dir = Path(OUTPUT_FOLDER)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        saved_count = 0
        error_count = 0
        
        # Словарь для статистики по папкам
        folder_stats = {}
        
        print(f"Сохранение {len(data)} записей в отдельные файлы (группировка по папкам)...")
        
        for i, record in enumerate(data, 1):
            demand_id = record.get('demand_id')
            
            if not demand_id:
                print(f"Запись #{i}: Ошибка - отсутствует demand_id")
                error_count += 1
                continue
            
            try:
                # Определяем папку для этой записи
                folder_name = get_folder_name_for_id(demand_id, max_files_per_folder)
                folder_path = output_dir / folder_name
                folder_path.mkdir(parents=True, exist_ok=True)
                
                # Формирование имени файла
                filename = folder_path / f"demand_{demand_id}_{timestamp}.json"
                
                # Подготовка данных для сохранения
                export_data = {
                    "demand_id": demand_id,
                    "database": database,
                    "export_date": datetime.now().isoformat(),
                    "data": record
                }
                
                # Сохранение данных
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(export_data, f, ensure_ascii=False, indent=2, default=convert_datetime)
                
                saved_count += 1
                
                # Обновляем статистику по папкам
                if folder_name in folder_stats:
                    folder_stats[folder_name] += 1
                else:
                    folder_stats[folder_name] = 1
                
                # Прогресс сохранения
                if i % 100 == 0 or i == len(data):
                    print(f"Сохранено записей: {saved_count}/{len(data)}")
                    print(f"Создано папок: {len(folder_stats)}")
                
            except Exception as e:
                print(f"Запись #{i} (demand_id: {demand_id}): Ошибка сохранения - {e}")
                error_count += 1
        
        print(f"\nСохранение завершено!")
        print(f"Успешно сохранено: {saved_count} файлов")
        print(f"Ошибок при сохранении: {error_count}")
        print(f"Создано папок: {len(folder_stats)}")
        
        # Статистика по папкам
        if folder_stats:
            print(f"\nСтатистика по папкам:")
            for folder_name, file_count in sorted(folder_stats.items()):
                print(f"  Папка {folder_name}: {file_count} файлов")
        
        return saved_count > 0
        
    except Exception as e:
        print(f"Ошибка сохранения всех данных в JSON: {e}")
        return False

def save_all_to_separate_files_with_subfolders(data, database):
    """Альтернативный метод: группировка по префиксу ID"""
    try:
        # Создание основной папки если ее нет
        output_dir = Path(OUTPUT_FOLDER)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        saved_count = 0
        error_count = 0
        
        print(f"Сохранение {len(data)} записей в отдельные файлы (по префиксам ID)...")
        
        for i, record in enumerate(data, 1):
            demand_id = record.get('demand_id')
            
            if not demand_id:
                print(f"Запись #{i}: Ошибка - отсутствует demand_id")
                error_count += 1
                continue
            
            try:
                # Определяем подпапку по первым 3 цифрам ID (например, для ID 12345 -> папка "12000")
                folder_prefix = (demand_id // 1000) * 1000
                folder_name = f"group_{folder_prefix:06d}"
                folder_path = output_dir / folder_name
                folder_path.mkdir(parents=True, exist_ok=True)
                
                # Формирование имени файла (без timestamp в имени для простоты)
                filename = folder_path / f"demand_{demand_id}.json"
                
                # Подготовка данных для сохранения
                export_data = {
                    "demand_id": demand_id,
                    "database": database,
                    "export_date": datetime.now().isoformat(),
                    "export_timestamp": timestamp,
                    "data": record
                }
                
                # Сохранение данных
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(export_data, f, ensure_ascii=False, indent=2, default=convert_datetime)
                
                saved_count += 1
                
                # Прогресс сохранения
                if i % 100 == 0 or i == len(data):
                    print(f"Сохранено записей: {saved_count}/{len(data)}")
                
            except Exception as e:
                print(f"Запись #{i} (demand_id: {demand_id}): Ошибка сохранения - {e}")
                error_count += 1
        
        print(f"\nСохранение завершено!")
        print(f"Успешно сохранено: {saved_count} файлов")
        print(f"Ошибок при сохранении: {error_count}")
        
        return saved_count > 0
        
    except Exception as e:
        print(f"Ошибка сохранения всех данных в JSON: {e}")
        return False

def format_single_data_for_display(data, database):
    """Форматируем данные одной записи для красивого вывода в консоль"""
    result = {
        "demand_id": data.get('demand_id'),
        "database": database,
        "export_date": datetime.now().isoformat(),
        "Основные данные из one_demand": {
            "Номер требования (n1)": data.get('n1'),
            "Номер требования (n2)": data.get('n2'),
            "ОГС": data.get('ogs'),
            "УФ": data.get('uf'),
            "Филиал ID": data.get('fl_id'),
            "Дата составления": data.get('datesost'),
            "Филиал добавления": data.get('fil_add'),
            "Филиал исполнения": data.get('fil_exec'),
            "Тип коммуникации": data.get('type_comm'),
            "Номер требования": data.get('num_dem'),
            "Номер договора": data.get('ndog'),
            "Дата договора": data.get('datedog'),
            "Номер заявки": data.get('nz'),
            "Тип оплаты": data.get('paytype'),
            "Тип требования (ID)": data.get('dem_type'),
            "Тип требования (Название)": data.get('dem_type_name'),
            "Тип требования (Кратко)": data.get('dem_type_short'),
            "Адрес объекта": data.get('addrob'),
            "Примечание": data.get('prim'),
            "Оплата клиента": data.get('pay_client'),
            "Цена": data.get('price'),
            "Не удалять": data.get('no_delete'),
            "Создал": data.get('createdby'),
            "Время создания": data.get('createtime'),
            "Изменил": data.get('modifiedby'),
            "Время изменения": data.get('modifytime'),
            "Источник": data.get('source'),
            "ID текущего документа": data.get('id_currant_d'),
            "Номер ЭОГ": data.get('eog_num'),
            "Метод уведомления": data.get('notification_method'),
            "ID объекта": data.get('id_object'),
            "Филиал": data.get('branch')
        }
    }
    
    return result

def display_single_record(data, database):
    """Отображаем данные одной записи"""
    print("\n" + "="*60)
    print("НАЙДЕНЫ СЛЕДУЮЩИЕ ДАННЫЕ:")
    print("="*60)
    
    # Форматирование данных для вывода
    formatted_data = format_single_data_for_display(data, database)
    
    # Вывод данных в консоль
    for category, values in formatted_data.items():
        if category not in ["demand_id", "database", "export_date"]:
            print(f"\n{category}:")
            for key, value in values.items():
                if isinstance(value, datetime):
                    display_value = value.strftime('%Y-%m-%d %H:%M:%S')
                elif value is None:
                    display_value = "Не указано"
                elif isinstance(value, bool):
                    display_value = "Да" if value else "Нет"
                elif isinstance(value, (int, float)):
                    display_value = str(value)
                else:
                    display_value = value
                print(f"  {key}: {display_value}")

def process_single_record_mode(database):
    """Режим обработки одной записи"""
    # Получение demand_id от пользователя
    try:
        demand_id = int(input("\nВведите id записи для поиска данных: "))
    except ValueError:
        print("Ошибка: Введите целое число для id записи")
        return
    
    print(f"\nПоиск данных для id записи: {demand_id} в БД {database}...")
    
    # Получение данных из БД
    data = get_single_demand_data(demand_id, database)
    
    if data:
        # Отображение данных
        display_single_record(data, database)
        
        # Сохранение в JSON
        formatted_data = format_single_data_for_display(data, database)
        if save_single_to_json(formatted_data, demand_id):
            print(f"\nДанные успешно сохранены в папку {OUTPUT_FOLDER}")
        else:
            print(f"\nОшибка при сохранении данных")
            
    else:
        print(f"\nДанные для id записи {demand_id} не найдены в базе {database}")

def process_all_records_mode(database):
    """Режим обработки всех записей"""
    print(f"\nРежим получения всех записей из базы данных: {database}")
    print(f"Данные будут сохранены в папку: {OUTPUT_FOLDER}")
    print(f"Файлы будут сгруппированы в подпапки (макс. {MAX_FILES_PER_FOLDER} файлов в папке)")
    
    # Запрос лимита записей
    limit_input = input("Введите количество записей для получения (Enter для всех): ").strip()
    limit = None
    
    if limit_input:
        try:
            limit = int(limit_input)
            if limit <= 0:
                print("Лимит должен быть положительным числом. Будут получены все записи.")
                limit = None
        except ValueError:
            print("Некорректный ввод. Будут получены все записи.")
    
    # Предупреждение для больших объемов данных
    if not limit:
        confirm = input(f"Будет получено ВСЕХ записей из таблицы one_demand (~1 млн записей). Продолжить? (да/нет): ").strip().lower()
        if confirm != 'да':
            print("Операция отменена.")
            return
    
    # Выбор метода группировки
    print("\nВыберите метод группировки файлов:")
    print("1. По диапазонам ID (рекомендуется)")
    print("2. По префиксам ID")
    group_method = input("Выберите метод (1-2): ").strip()
    
    # Получение всех данных
    print(f"\nНачало получения данных...")
    start_time = time.time()
    
    all_data = get_all_demands_data(database, limit)
    
    if all_data:
        elapsed_time = time.time() - start_time
        print(f"\nПолучение данных завершено за {elapsed_time:.2f} секунд")
        print(f"Скорость обработки: {len(all_data)/elapsed_time:.2f} записей/сек")
        
        # Сохранение всех данных в отдельные файлы
        print(f"\nНачало сохранения данных в отдельные файлы...")
        save_start_time = time.time()
        
        success = False
        if group_method == '1':
            success = save_all_to_separate_files_grouped(all_data, database)
        elif group_method == '2':
            success = save_all_to_separate_files_with_subfolders(all_data, database)
        else:
            print("Неверный выбор метода. Используем метод по умолчанию.")
            success = save_all_to_separate_files_grouped(all_data, database)
        
        if success:
            save_elapsed_time = time.time() - save_start_time
            print(f"\nСохранение данных завершено за {save_elapsed_time:.2f} секунд")
            print(f"Общее время выполнения: {elapsed_time + save_elapsed_time:.2f} секунд")
            
            # Статистика
            print(f"\nСтатистика:")
            print(f"  Всего записей получено: {len(all_data)}")
            
            if len(all_data) > 0:
                # Подсчет записей по типам требований
                type_stats = {}
                for record in all_data:
                    type_name = record.get('dem_type_name', 'Не указан')
                    type_stats[type_name] = type_stats.get(type_name, 0) + 1
                
                print(f"\n  Распределение по типам требований:")
                for type_name, count in sorted(type_stats.items(), key=lambda x: x[1], reverse=True)[:10]:
                    percentage = (count / len(all_data)) * 100
                    print(f"    {type_name}: {count} записей ({percentage:.1f}%)")
                
                if len(type_stats) > 10:
                    print(f"    ... и еще {len(type_stats) - 10} других типов")
        else:
            print(f"\nОшибка при сохранении данных")
    else:
        print(f"\nНе удалось получить данные из базы {database}")

def display_menu():
    """Отображаем меню выбора режима работы"""
    print("\n" + "="*60)
    print("ВЫБЕРИТЕ РЕЖИМ РАБОТЫ:")
    print("="*60)
    print("1. Поиск одной записи по id")
    print("2. Сохранить все записи из таблицы one_demand")
    print("3. Показать путь к папке сохранения")
    print("4. Выход")
    print("="*60)

def show_output_folder_info():
    """Показываем информацию о папке сохранения"""
    output_path = Path(OUTPUT_FOLDER)
    
    print(f"\nИнформация о папке сохранения:")
    print(f"Путь: {OUTPUT_FOLDER}")
    
    if output_path.exists():
        # Считаем общее количество JSON файлов и папок
        total_files = 0
        total_size = 0
        folder_count = 0
        
        # Проверяем папки рекурсивно
        for root, dirs, files in os.walk(output_path):
            folder_count += len(dirs)
            json_files = [f for f in files if f.endswith('.json')]
            total_files += len(json_files)
            
            for file in json_files:
                file_path = Path(root) / file
                total_size += file_path.stat().st_size
        
        print(f"Папка существует")
        print(f"Количество подпапок: {folder_count}")
        print(f"Количество JSON файлов: {total_files}")
        print(f"Общий размер: {total_size / 1024 / 1024:.2f} MB")
        
        if total_files > 0:
            print(f"\nСтруктура папок (первые 10):")
            # Показываем первые 10 папок
            folders = [d for d in output_path.iterdir() if d.is_dir()]
            for i, folder in enumerate(sorted(folders)[:10], 1):
                folder_files = list(folder.glob("*.json"))
                print(f"  {i}. {folder.name}: {len(folder_files)} файлов")
            
            if len(folders) > 10:
                print(f"  ... и еще {len(folders) - 10} папок")
    else:
        print(f"Папка не существует, будет создана при сохранении данных")

def main():
    """Основная функция программы"""
    print("=== Программа для получения данных из БД ===\n")
    print(f"Папка сохранения: {OUTPUT_FOLDER}")
    print(f"Файлы группируются в подпапки (макс. {MAX_FILES_PER_FOLDER} файлов в папке)")
    
    # Настройка прокси
    setup_proxy()
    
    # Тестирование подключения
    if not test_proxy_connection():
        print("Предупреждение: проблемы с прокси соединением")
    
    # Нахождение правильной базы данных
    print("\nПоиск правильной базы данных...")
    correct_database = find_correct_database()
    
    if not correct_database:
        # Если автоматический поиск не удался, запрос у пользователя
        print("\nАвтоматический поиск не удался.")
        print("Пожалуйста, введите имя базы данных вручную:")
        correct_database = input("Имя базы данных: ").strip()
    
    if not correct_database:
        print("Ошибка: Не указана база данных")
        return
    
    print(f"\nИспользуем базу данных: {correct_database}")
    
    # Основной цикл программы
    while True:
        display_menu()
        
        choice = input("\nВыберите режим (1-4): ").strip()
        
        if choice == '1':
            process_single_record_mode(correct_database)
        elif choice == '2':
            process_all_records_mode(correct_database)
        elif choice == '3':
            show_output_folder_info()
        elif choice == '4':
            print("\nВыход из программы.")
            break
        else:
            print("\nНекорректный выбор. Пожалуйста, выберите 1, 2, 3 или 4.")
        
        # Пауза перед следующим выбором
        if choice in ['1', '2', '3']:
            input("\nНажмите Enter для продолжения...")

if __name__ == "__main__":
    main()