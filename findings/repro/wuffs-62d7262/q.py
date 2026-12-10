import sys,struct,subprocess
def run(binary, data, fmt=0):
    req=bytes([1,fmt,0])+struct.pack('<I',len(data))+data
    p=subprocess.run([binary],input=req,capture_output=True,timeout=30)
    o=p.stdout; st=o[0]; n=struct.unpack('<I',o[1:5])[0]; return st,o[5:5+n]
if __name__=="__main__":
    d=open(sys.argv[2],'rb').read()
    print(run(sys.argv[1],d))
