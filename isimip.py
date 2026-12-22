# coding=utf-8

from isimip_client.client import ISIMIPClient
import time
import zipfile
from pathlib import Path

# install required dependencies with `pip install requests structlog`
import requests

url = 'https://files.isimip.org/api/v2'

paths = [
    'ISIMIP3b/InputData/climate/atmosphere/bias-adjusted/global/daily/ssp585/GFDL-ESM4/gfdl-esm4_r1i1p1f1_w5e5_ssp585_tas_global_daily_2015_2020.nc'
]

data = {
    'paths': paths,
    'operations': [
        {
            'operation': 'select_point',
            'point': [
                33.893571,        # longitude
                44.828244        # latitude
            ],
            'output_csv': False  # optional: set to True to get a CSV file instead of NetCDF
        }
    ]
}

download_path = 'd:/CMIP6/ISIMIP3b/'

# perform the initial request to the server
response = requests.post(url, json=data)

try:
    response.raise_for_status()  # check if the request was successfull
    job = response.json()        # extract the job object from the response
except (requests.exceptions.HTTPError, requests.exceptions.JSONDecodeError):
    print('job submission failed' + response.text)
else:
    print('job submitted' + job.get('id') + job.get('status'))

    while job.get('status') in ['queued', 'started']:
        # wait for 4 sec
        time.sleep(4)

        # check the status of the job
        job = requests.get(job['job_url']).json()

    if job.get('status') == 'finished':
        # download file
        zip_path = Path(download_path) / job['file_name']
        zip_path.parent.mkdir(exist_ok=True)
        with requests.get(job['file_url'], stream=True) as response:
            with zip_path.open('wb') as fp:
                for chunk in response.iter_content(chunk_size=8192):
                     fp.write(chunk)

        # extract zip file
        out_path = zip_path.with_suffix('')
        out_path.mkdir(exist_ok=True)
        print('extracting' + str(out_path.resolve()))
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(out_path)


# client = ISIMIPClient()
#
# response = client.files(
#     simulation_round='ISIMIP3b',
#     product='InputData',
#     climate_forcing='gfdl-esm4',
#     climate_scenario='ssp370',
#     climate_variable='pr',
#     mask_bbox='[31, 40.5, 55, 59]' # Example syntax  c(59, 31, 55, 40.5), # координаты Север/Запад/Юг/Восток
# )
# # response = client.datasets(query='gfdl-esm4 ssp370 pr')
# for r in response:
#     print(r['pretty_specifiers'])
#     client.download(r['file_url'], path='d:/CMIP6/ISIMIP3b/')