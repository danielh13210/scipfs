import sys
import os
import requests
import redis
from lxml import html
from urllib.parse import urlparse
import json
import subprocess
BASE_URL=os.environ.get('BASE_URL',"")

this_dir=os.path.dirname(__file__)
f=open(os.environ['JSON_CONFIG'])
config=json.load(f)
f.close()


def get_vpath(link_node):
  url=link_node.xpath("./@href")[0]
  vpath=urlparse(url).path
  return vpath

def get_entities_in_series(series,redis_conn):
    # transparent cache
    series_vpath=series.lower()
    data=subprocess.check_output([os.path.join(this_dir,"backends",os.environ.get('BACKEND','crom')),series_vpath],text=True)
    lines=data.splitlines()
    html_content='\n'.join(lines[:-1])
    d=html.fromstring(html_content)
    series_list=d.xpath(config.get('serieslist_scp_matcher_xpath','//div[contains(@class,"content-panel")]/ul/li/a'))
    series_list=dict((a.xpath("./text()")[0],get_vpath(a).lstrip('/')) for a in series_list)
    redis_conn.hset(f'series-{series}',mapping=series_list)
    redis_conn.expire(f'series-{series}',3600)
    if redis_conn.get(f'series-{series}.renewing') is not None:
        redis_conn.delete(f'series-{series}.renewing')
    print(json.dumps(series_list),end="")

redis_addr=os.environ['REDIS_URI']
redis_conn=redis.Redis.from_url(redis_addr)
get_entities_in_series(sys.argv[1],redis_conn)
