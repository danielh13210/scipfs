#!/usr/bin/env python3
import os
import sys
import errno
from stat import S_IFDIR, S_IFREG
from time import time
from fuse import FUSE, FuseOSError, Operations, fuse_get_context
from permissions import verify_access
import time
import redis
from redis.commands.json.path import Path
import subprocess
import json
from selinux_fuse_helper import mount_fuse
import signal
import threading
from sqlalchemy import create_engine, text, String, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

engine=create_engine(os.environ.get("POSTGRES_URI"))
class _Base(DeclarativeBase):pass
class User(_Base):
    __tablename__="uids"
    uid: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)

class Permission(_Base):
    __tablename__="permissions"
    username: Mapped[str] = mapped_column(ForeignKey("uids.username"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(100), primary_key=True)

class Clearance(_Base):
    __tablename__="clearances"
    username: Mapped[str] = mapped_column(ForeignKey("uids.username"), primary_key=True)
    clearance: Mapped[int] = mapped_column()

class AccessExpression(_Base):
    __tablename__="access_expressions"
    vpath: Mapped[str] = mapped_column(primary_key=True)
    access_expression: Mapped[str] = mapped_column(String(2000))

_Base.metadata.create_all(engine)

config_file=open(os.environ['JSON_CONFIG'],'r')
json_config=json.load(config_file)
oft={}

def expand_series(series):
    if "additional_series" in json_config and series in json_config["additional_series"]:
        return json_config["additional_series"][series]
    ch1=series[0]
    if ch1=='0' and not json_config.get('always_numbered_series_suffix',False):
        return 'scp-series'
    series_vpath='lost-scp-series' if ch1=='L' else f'scp-series-{int(ch1)+1}'
    return series_vpath

def get_document(entity_id,redis_conn):
    entity_id=entity_id.lower()
    cached_content=redis_conn.get(entity_id)
    if cached_content:
        ttl=redis_conn.ttl(entity_id)
        if ttl<=600:
            could_lock=redis_conn.set(entity_id+'.renewing','',nx=True,ex=30)
            if could_lock:
                subprocess.Popen(["python3","read_helper.py",entity_id],stdout=subprocess.DEVNULL)
        return cached_content.decode()
    else:
        could_lock=redis_conn.set(entity_id+'.renewing','',nx=True,ex=30)
        if could_lock:
            out=subprocess.check_output(["python3","read_helper.py",entity_id],text=True)
            return out
        else:
            while redis_conn.get(entity_id+'.renewing') is not None:
                time.sleep(0.2)
            cached_content=redis_conn.get(entity_id)
            return cached_content.decode()

def all_entities_in_series(series,redis_conn):
    series=str(series)
    series=series.lower()
    #cached_content=redis_conn.get(f'series-{series}')
    if redis_conn.exists(f'series-{series}'):
        ttl=redis_conn.ttl(f'series-{series}')
        if ttl<=600:
            could_lock=redis_conn.set(f'series-{series}.renewing','',nx=True,ex=30)
            if could_lock:
                subprocess.Popen(["python3","series_read_helper.py",series],stdout=subprocess.DEVNULL)
        keys=redis_conn.hkeys(f"series-{series}")
    else:
        could_lock=redis_conn.set(f'series-{series}.renewing','',nx=True,ex=30)
        if could_lock:
            out=subprocess.check_output(["python3","series_read_helper.py",series],text=True)
            keys=json.loads(out)
        else:
            while redis_conn.get(f'series-{series}.renewing') is not None:
                time.sleep(0.2)
            keys=redis_conn.hkeys(f'series-{series}')
    keys=list(map(lambda o:o.decode('utf-8') if isinstance(o,bytes) else o,keys))
    return keys

def get_vpath_for_entity(series,name,redis_conn):
    return redis_conn.hget(f'series-{series}',name).decode('utf-8')

def entity_exists(series,name,redis_conn):
    if not redis_conn.exists(f'series-{series}'):
        return name in all_entities_in_series(series,redis_conn)
    return redis_conn.hexists(f'series-{series}',name)



"""def ensure_security_loaded():
    if not redis_conn.exists('security'):
        with engine.connect() as conn:
            for uid,username in conn.execute(text("SELECT uid, username FROM uids")):
                redis_conn.json().set("security",f"$.uids.{uid}",username)
            for username,permission in conn.execute(text("SELECT uid, username FROM uids")):"""

def create_base_structure(redis_conn):
    if not redis_conn.exists("security"):
        redis_conn.json().set('security','$',{"uids":{},"permissions":{},"clearances":{},"access_expressions":{}})

def get_username(uid,redis_conn):
    create_base_structure(redis_conn)
    res = redis_conn.json().get("security", f"$.uids.{uid}")
    if isinstance(res, list) and len(res) == 1 and isinstance(res[0], str):
        return res[0] if res[0]!="--null" else None
    else:
        with engine.connect() as conn:
            result=conn.execute(text("SELECT username FROM uids WHERE uid=:uid"),{"uid":uid}).scalar()
            redis_conn.json().set("security", f"$.uids.{uid}", result if result is not None else "--null")
            return result

def get_clearance(username,redis_conn):
    create_base_structure(redis_conn)
    res = redis_conn.json().get("security", f"$.clearances.{username}")
    if isinstance(res, list) and len(res) == 1 and isinstance(res[0], int):
        return res[0]
    else:
        with engine.connect() as conn:
            result=conn.execute(text("SELECT clearance FROM clearances WHERE username=:username"),{"username":username}).scalar()
            if result is None: raise NameError(f"Username not found: {username}")
            redis_conn.json().set("security", f"$.clearances.{username}", result)
            return result

def all_permissions(username,redis_conn):
    create_base_structure(redis_conn)
    res = redis_conn.json().get("security", f"$.permissions.{username}")
    if isinstance(res, list) and len(res) == 1 and isinstance(res[0], list):
        return res[0]
    else:
        with engine.connect() as conn:
            result=conn.execute(text("SELECT permission FROM permissions WHERE username=:username"),{"username":username}).scalars()
            result=list(result)
            redis_conn.json().set("security", f"$.permissions.{username}", result)
            return result

class SCPDatabaseFilesystem(Operations):
    def __init__(self,redis_conn):
        self._redis_conn=redis_conn

    def getattr(self, path, fh=None):
        if path=='/':
            return {
                'st_mode': S_IFDIR | 0o555,  # It's a directory, rwxr-xr-x permissions
                'st_nlink': 12,
                'st_size': 4096,
                'st_ctime': 0,
                'st_mtime': 0,
                'st_atime': 0
            }
        elif os.path.dirname(path)=='/':
            if os.path.basename(path) not in self.readdir('/',None):
                raise FuseOSError(errno.ENOENT)
            return {
                'st_mode': S_IFDIR | 0o555,  # It's a directory, rwxr-xr-x permissions
                'st_nlink': 2,
                'st_size': 4096,
                'st_ctime': 0,
                'st_mtime': 0,
                'st_atime': 0
            }
        elif entity_exists(expand_series(os.path.basename(os.path.dirname(path))),os.path.basename(path)[:-4],self._redis_conn):
            return {
                'st_mode': S_IFREG | 0o444,  # It's a file, rwxr-xr-x permissions
                'st_nlink': 1,
                'st_size': 2**20,
                'st_ctime': 0,
                'st_mtime': 0,
                'st_atime': 0
            }
        else:
            raise FuseOSError(errno.ENOENT)

    def readdir(self, path, _fh):
        yield '.'
        yield '..'
        if path == "/":
            for i in range(0, 10):
                yield f"{i}XXX"
            yield "LXXX"
            yield from json_config.get("additional_series",{})
        else:
            series_vpath=expand_series(os.path.basename(path))
            for entity in all_entities_in_series(series_vpath,self._redis_conn):
                yield entity+'.scp' # add extension
    def open(self, path, flags):
        from secrets import randbits
        file_name=os.path.basename(path)
        series=expand_series(os.path.basename(os.path.dirname(path)))
        vpath=get_vpath_for_entity(series,file_name[:-4],self._redis_conn)
        uid, _gid, pid=fuse_get_context()
        if not (username:=get_username(uid,self._redis_conn)):
             raise FuseOSError(errno.EACCES)
        groups=all_permissions(username,self._redis_conn)
        clearance=get_clearance(username,self._redis_conn)
        if not verify_access(vpath,username,groups,clearance,self._redis_conn):
          raise FuseOSError(errno.EACCES)
        reader_id=0
        while reader_id == 0 or reader_id in oft:
          reader_id=randbits(64)
        oft[reader_id]=vpath
        return reader_id

    def read(self, path, size, offset, fh):
        vpath=oft[fh]
        uid, _gid, pid=fuse_get_context()
        if not (username:=get_username(uid,self._redis_conn)):
             raise FuseOSError(errno.EACCES)
        groups=all_permissions(username,self._redis_conn)
        clearance=get_clearance(username,self._redis_conn)
        if not verify_access(vpath,username,groups,clearance,self._redis_conn):
          raise FuseOSError(errno.EACCES)
        return get_document(vpath,self._redis_conn).encode('utf-8')[offset:offset+size]

    def release(self, _, fh):
        del oft[fh]
if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <mountpoint> <source_name>")
        sys.exit(1)

    mountpoint = sys.argv[1]
    redis_addr=os.environ['REDIS_URI']
    redis_conn=redis.Redis.from_url(redis_addr)
    fuse_fd = mount_fuse(
        source=sys.argv[2],
        mountpoint=mountpoint,
        subtype="scp_foundation",
        selinux_context=os.environ.get("SELINUX_CONTEXT") or None
    )

    def unmount_now():
        subprocess.run(["umount","-l",mountpoint],check=True)
    signals = {signal.SIGTERM, signal.SIGINT}
    signal.pthread_sigmask(signal.SIG_BLOCK, signals)
    def _watcher():
        sig = signal.sigwait(signals)
        unmount_now()
    threading.Thread(target=_watcher, daemon=True).start()

    FUSE(SCPDatabaseFilesystem(redis_conn), f'/dev/fd/{fuse_fd}', foreground=True, direct_io=True, nothreads=sys.gettrace() is not None or (hasattr(sys, "monitoring") and sys.monitoring.get_tool(sys.monitoring.DEBUGGER_ID) is not None))
