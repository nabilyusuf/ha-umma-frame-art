"""Build a self-contained component archive without secrets or runtime files."""
import io,json,pathlib,tarfile,hashlib
root=pathlib.Path(__file__).resolve().parent
out=root/'light-dashboard-ha.tar.gz'
with tarfile.open(out,'w:gz') as tar:
    def add(file,name):
        info=tar.gettarinfo(str(file),arcname='light_dashboard/'+name)
        info.uid=info.gid=0;info.uname=info.gname='';info.mode=0o644
        with file.open('rb') as stream:tar.addfile(info,stream)
    add(root/'ha-component/__init__.py','__init__.py')
    add(root/'ha-component/manifest.json','manifest.json')
    for name in ('server.py','config.json','manual-prayers.example.json'):
        add(root/name,name)
    for file in sorted((root/'static').iterdir()):
        if file.is_file():add(file,'static/'+file.name)
print(hashlib.sha256(out.read_bytes()).hexdigest())
