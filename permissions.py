def verify_access(vpath,user,groups):
  if vpath=='scp-001' and 'access_001' not in groups:
    return False
  return True
