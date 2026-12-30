from sqlalchemy import create_engine, text
import os
engine=create_engine(os.environ.get("POSTGRES_URI"))

def get_access_expression(vpath,redis_conn):
    from fuse_server import create_base_structure
    create_base_structure(redis_conn)
    res = redis_conn.json().get("security", f"$.access_expressions.{vpath}")
    if isinstance(res, list) and len(res) == 1 and isinstance(res[0], str):
        return res[0]
    else:
        with engine.connect() as conn:
            result=conn.execute(text("SELECT access_expression FROM access_expressions WHERE vpath=:vpath"),{"vpath":vpath}).scalar()
            redis_conn.json().set("security", f"$.access_expressions.{vpath}", result)
            return result

def verify_access(vpath,user,groups,clearance,redis_conn):
    expression=get_access_expression(vpath,redis_conn)
    try:
        compiled=compile(expression,f"permission for {vpath}","eval")
    except:
        compiled=compile(expression,f"permission for {vpath}","exec")
        safe_global={'__builtins__':{},'user':user,'groups':groups,'clearance':clearance}
        results={}
        exec(compiled,safe_global,results)
        return results['result']
    else:
        return eval(compiled)
