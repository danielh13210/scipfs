import sys
import os
import requests
import redis
from lxml import html
from urllib.parse import urlparse
import json
BASE_URL=os.environ.get('BASE_URL',"")

this_dir=os.path.dirname(__file__)

def get_vpath(link_node):
  url=link_node.xpath("./@href")[0]
  vpath=urlparse(url).path
  return vpath

def get_entities_in_series(series,redis_conn):
    # transparent cache
    series_vpath=series.lower()
    resp=requests.get(f'{BASE_URL}/{series_vpath}')
    d=html.document_fromstring(resp.text)
    series_list=d.xpath('//div[@id="page-content"]/div[contains(@class,"content-panel")]/ul/li/a')
    series_list=dict((a.xpath("./text()")[0],get_vpath(a).lstrip('/')) for a in series_list)
    redis_conn.hset(f'series-{series}',mapping=series_list)
    redis_conn.expire(f'series-{series}',3600)
    if redis_conn.get(f'series-{series}.renewing') is not None:
        redis_conn.delete(f'series-{series}.renewing')
    print(json.dumps(series_list),end="")

redis_addr=os.environ['REDIS_URI']
redis_conn=redis.Redis.from_url(redis_addr)
get_entities_in_series(sys.argv[1],redis_conn)
