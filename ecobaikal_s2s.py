# coding=utf-8
import time
import datetime
import matplotlib.pyplot as plt
import os
import subprocess
import pandas as pd
from datetime import timedelta
from dateutils import relativedelta
import argparse
from pathlib import Path

from google.protobuf.internal.well_known_types import Timestamp

# import logging
# from logging.handlers import RotatingFileHandler
from oper_tools import check_meteo, short_corr, graphShort, readShort
from settings import Settings

sets = Settings()

def ecorun(date_start, date_end, meteo_path, hydro_path, baspath, exepath, exename, ens_flag, dir_CT, dir_out,
           source_name):
    """
        Запуск расчета по модели ECOMAG

        :param date_start: дата начала расчета
        :type date_start: datetime.date
        :param date_end: дата конца расчета
        :type date_end: datetime.date
        :param meteo_path: полный путь к директории с метеоданными
        :type meteo_path: str
        :param baspath: полный путь к директории Bas
        :type baspath: str
        :param exepath: полный путь к директории model
        :type exepath: str
        :param exename: имя исполняемого файла модели
        :type exename: str
        :param ens_flag: str указатель типа расчета (diagnosis, ensemble)
        :type ens_flag: str
        :param dir_CT: str полный путь к директории с начальными условиями (контрольная точка)
        :type dir_CT: str
        :param dir_out: str полный путь к директории с результатами
        :type dir_out: str

        """

    print(date_start, date_end, meteo_path, baspath, exepath, ens_flag, dir_CT, dir_out)
    # проверка наличия директории и файла для записи - без Critery.rez не запустится ECOMAG
    newdirout = dir_out + '\\' + date_end.strftime("%Y%m%d")
    # если нет такой директории, он создаст ее сам и в ней пустой файл Critery.rez
    if not os.path.exists(newdirout):
        os.makedirs(newdirout)
        open(newdirout + '\Critery.rez', 'w').close()

    if isinstance(date_start, Timestamp):
        print('date start not date')
        date_start = pd.to_datetime(date_start).date()
    if not isinstance(date_end, Timestamp):
        print('date end not date')
        date_end = pd.to_datetime(date_end, unit='ms').date()

    # пишем в atime.bas новые даты, дни года и продолжительность расчета
    atime = open(baspath + '\\' +'atime.bas', 'w')
    atime.truncate()
    atime.write(date_start.strftime("%d.%m.%Y") + " " + date_end.strftime("%d.%m.%Y") + '\n')
    atime.write(str(date_start.timetuple().tm_yday) + " " + str(abs(date_end - date_start).days))
    atime.close()

    # меняем значения в kpoint.bas в зависимости от варианта расчета: "0" если ансамбль, "2" если диагноз
    with open(baspath + '\kpoint.bas', 'w') as kpt:
        kpt.truncate()
        if ens_flag == 'diagnosis':
            kpt.write('2 1 1')
        elif ens_flag == 'ensemble':
            kpt.write('0 1 1')
        kpt.close()

    # читаем из pathen.bas старые настройки и меняем их по очереди
    with open(exepath + '\pathen.bas', 'r+') as pathen:
        lines = []
        lines = pathen.read().splitlines()
        lines[0] = baspath
        lines[1] = baspath[0:-4] + '\\Graf'
        lines[2] = baspath[0:-4] + '\\Result'
        # метеорология
        lines[3] = meteo_path
        # контрольная точка - каждый раз разная
        lines[6] = dir_CT + '\\' + date_start.strftime("%Y%m%d")
        # print(lines[6])
        # выходной каталог
        lines[5] = dir_out + '\\' + date_end.strftime("%Y%m%d")
        # перематываем файл в начало и переписываем его с новыми значениями
        pathen.truncate(0)
        pathen.seek(0)
        pathen.writelines(["%s\n" % item for item in lines])

    # запускаем расчет
    os.chdir(exepath)
    with subprocess.Popen(exepath + '\\' + exename, shell=True, stderr=subprocess.PIPE) as result:
        _, err = result.communicate()
        if err:
            print(datetime.datetime.now().strftime("%d.%m.%Y %H:%M:%S") + err.decode("utf-8"))
        print(result)


class NoFolderFoundError(Exception):
    """Custom exception raised when no matching folder is found."""
    pass


def find_CT(
        base_date_str: str,
        base_path: str = '.',
        max_days_back: int = 365):
    """
    Find the first existing folder by checking dates sequentially backwards.
    Starts from base_date and goes backwards day by day until finding an existing folder.

    Args:
        base_date_str: Initial date string in YYYY-MM-DD format
        base_path: Base directory path to look for folders
        max_days_back: Maximum number of days to check backwards

    Returns:
        The date object of the first existing folder found

    Raises:
        ValueError: If the date string is invalid
        NoFolderFoundError: If no folder found within max_days_back
    """
    # Parse the initial date
    try:
        base_date = datetime.datetime.strptime(base_date_str, '%Y-%m-%d').date()
    except ValueError as e:
        raise ValueError(f"Неправильный формат даты '{base_date_str}'. Требуется YYYY-MM-DD") from e

    base_dir = Path(base_path)

    # Check if base path exists
    if not base_dir.exists():
        raise NoFolderFoundError(f"Нет такой папки: {base_path}")

    # Check dates sequentially backwards
    for days_back in range(max_days_back + 1):
        check_date = base_date - timedelta(days=days_back)
        folder_name = check_date.strftime('%Y%m%d')
        folder_path = base_dir / folder_name

        if folder_path.exists() and folder_path.is_dir():
            if days_back == 0:
                print(f"Контрольная точка на дату выпуска прогноза есть: {folder_name}")
            else:
                print(f"Найдена ближайшая контрольная точка к дате выпуска прогноза: {folder_name} ({days_back} дней назад)")
            return check_date

    # If none found, raise an error
    raise NoFolderFoundError(
        f"Не найдено контрольной точки в окрестности {max_days_back} дней до даты выпуска прогноза "
        f"{base_date.strftime('%Y-%m-%d')} в директории {base_path}"
    )


def ecocycle(dates, lead, params):
    """

    :param dates:       список со всеми датами начала расчета
    :param lead:        заблаговременность
    :param params:      список с параметрами
    :return:
    """
    # проверка на совпадение директорий для КТ и результатов
    if params['dir_CT'] == params['dir_out']:
        print('Директории для сохранения начальных условий и результатов расчета совпадают. Пожалуйста, измените!')
        quit()

    # меняем значения в basin.bas в зависимости от типа прогноза: 4 створа если краткосрочный, 1 если долгосрочный
    with open(params['baspath'] + '/basin.bas', 'w') as bas:
        bas.truncate()
        bas.write('4 \n 1 2 3 4')
        bas.close()

    # цикл по всем пришедшим датам
    for date in dates:
        if isinstance(date, str):
            date = datetime.datetime.strptime(date, "%Y-%m-%d").date()
        elif isinstance(date, Timestamp):
            # date = datetime.datetime.fromtimestamp(date)
            date = pd.to_datetime(date)
        # расчет по ERA5Land
        model_end = date
        # проверка на наличие КТ для начала расчета

        # новая версия
        try:
            model_start = find_CT(model_end.strftime("%Y-%m-%d"), params['dir_CT'], max_days_back=450)
            print(f"Найдена КТ за дату: {model_start.strftime('%Y%m%d')}")

        except NoFolderFoundError as e:
            print(f"КТ не найдена: {e}")
            model_start = pd.to_datetime('1981-01-01').date()
            print(f"Старт расчета КТ: {model_start.strftime('%Y%m%d')}")

        # расчет контрольной точки
        old_meteo = params['meteo_path']
        params['meteo_path'] = params['meteo_path'] + '\\Eraland\\'
        old_dir_out = params['dir_out']
        params['dir_out'] = 'd:\\EcoBaikal\\Archive\\004\\CT\\'
        print('ERA5Land', model_start, model_end, params['meteo_path'], params['dir_out'])
        ecorun(model_start, model_end, **params)

        # сохраняем датафрейм контрольной точки для последующего сшивания с прогнозами
        s2s_df = readShort(params['dir_out'] + model_end.strftime("%Y%m%d")  + '\\' + params['source_name'])
        s2s_df.drop(columns='lag', inplace=True)
        s2s_df['ens'] = '99'
        params['dir_out'] = old_dir_out  # возвращаем директорию для результатов Archive/002/RES
        params['meteo_path'] = old_meteo  # возвращаем общий путь, откуда берем метео

        # сам прогноз
        # print(r'Старт прогноза')
        # для метеорологических (не ансамблевых) прогнозов меняем папку с метео на нужную, сохраняя старую
        old_meteo = params['meteo_path']
        for s in range(0, 25):
            # params['meteo_path'] = params['meteo_path'] + '\\S2S\\' + date.strftime("%y%m%d") + '\\' + str(s) + '\\'
            params['meteo_path'] = 'D:\\Data\\S2S\\BAS\\' + date.strftime("%Y%m%d") + '\\' + str(s) + '\\'
            model_start = date
            model_end = model_start + relativedelta(months=lead)
            print(r'Старт прогноза по S2S', model_start, model_end, params['meteo_path'], params['dir_out'])
            # первый расчет прогноза без коррекции
            # ecorun(model_start, model_end, **params)

            res = readShort(params['dir_out'] + '\\' + model_end.strftime("%Y%m%d") + '\\' + params['source_name'])
            res.drop(columns='lag', inplace=True)
            res['ens'] = s
            s2s_df = pd.concat([s2s_df, res], ignore_index=True)
        params['meteo_path'] = old_meteo
        s2s_df.to_csv(params['dir_out'] + '\\' + model_end.strftime("%Y%m%d") + '\\' + 's2s_' + model_end.strftime("%Y%m%d") + '.txt')
        print(s2s_df.head())
        # коррекция и запись sbrosXX.bas
        # short_corr(date=date)


def read_params(param_path):
    with open(param_path) as f:
        params = dict(x.rstrip().split(",", 1) for x in f)
    f.close()
    return params


def datelist(date_start, date_end, freq_type, freq):
    # массив для всех дат
    dates_arr = []

    if freq_type == 'days':
        freq_type = 'D'
    elif freq_type == 'months':
        freq_type = 'MS'
    elif freq_type == 'years':
        freq_type = 'AS-MAR'

    ds = datetime.datetime.strptime(date_start, "%Y-%m-%d")
    de = datetime.datetime.strptime(date_end, "%Y-%m-%d")
    # цикл для генерирования дат
    for year in range(ds.year, de.year + 1, 1):
        ffreq = freq + freq_type
        dates = pd.date_range(start=datetime.date(year=year, month=ds.month, day=ds.day),
                              end=datetime.date(year=year, month=de.month, day=de.day),
                              freq=ffreq)
        for dt in dates:
            dates_arr.append(dt.strftime("%Y-%m-%d"))
    return dates_arr


# главный модуль
if __name__ == "__main__":
    params = read_params(os.path.join(sets.MODEL_DIR, 'baikal_s2s.txt'))
    dates = []
    # for y in range(int(params['year_start']), int(params['year_end']) + 1):
    dates = pd.date_range(start=pd.to_datetime('1979-05-01'), end=pd.to_datetime('2025-10-01'), freq='MS')
    dates = dates[dates.month.isin([5, 6, 7, 8, 9, 10])]
    # dates = [day for days in dates for day in days]
    print(dates)
    # print(params['year_start'], params['year_end'])
    ecocycle(dates, 2, params)
    # ecocycle(['2025-05-22'], 10, params)
