"""Download pinned public build inputs. Never scan local user folders."""
from pathlib import Path
import tempfile,hashlib,zipfile,tarfile,shutil,subprocess,sys,urllib.request,os
E5='https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/'
ARG='translate-en_ru-1_9/'
FILES={
'model/e5.onnx':'F80102D3F2A1229F387D3C81909990D8945513E347B0EAB049F7DE3C6F98C193',
'model/tokenizer.json':'0B44A9D7B51C3C62626640CDA0E2C2F70FDACDC25BBBD68038369D14EBDF4C39',
'words.json':'35C960753A1EF1FECBC672C8319CE711AF72B9D7B4AD3EBBFFF434A6A56E38AF',
'rclone.exe':'A85E45EA173C71FBA29698C784A2AF6173A3BAAFC522E67B409C3DE6C4AD80C7',
ARG+'model/config.json':'3F1A3CC20B961C1FE0E6007E8CA663730C4A8B82FA54073FDE03EDF1402C6726',
ARG+'model/model.bin':'C262CCE6A506447D4B3C7A899787694DF13783340BA67F0DF3ECBF046AE27924',
ARG+'model/shared_vocabulary.json':'5E39116C77F19B90841F9B0D0DBE4E38ECF6EADD43DFF40EA1415104F441C720',
ARG+'sentencepiece.model':'CDD7FD3F6B069CD1BAA90D95682EC6851119AE0D734438BA85D3678B2F1E2A66',
ARG+'README.md':'AE9D1FA7D28837433EB979E5E442C3907FA84D10458FF9F3D23EB372BF0061CD'}
def check(path,sha):
    with open(path,'rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest().upper()!=sha:raise ValueError('Unexpected SHA-256: '+str(path))
def copy(stream,name):
    dest=Path(name);dest.parent.mkdir(exist_ok=True,parents=True)
    with stream,dest.open('xb') as f:shutil.copyfileobj(stream,f)
def download(url,name,sha):
    if not Path(name).exists():copy(urllib.request.urlopen(url,timeout=150),name)
    check(name,sha)
def prepare():
    download(E5+'tokenizer.json','model/tokenizer.json',FILES['model/tokenizer.json'])
    download(E5+'onnx/model_quantized.onnx','model/e5.onnx',FILES['model/e5.onnx'])
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        if not Path('rclone.exe').exists():
            download('https://downloads.rclone.org/v1.76.1/rclone-v1.76.1-windows-amd64.zip',tmp/'r.zip','DD427474E0CDB8BF1461C742340C893F153EC7BEDE92E5C1C80659248EC1DFA8')
            with zipfile.ZipFile(tmp/'r.zip') as z:copy(z.open('rclone-v1.76.1-windows-amd64/rclone.exe'),'rclone.exe')
        missing=[s for s in FILES if s.startswith(ARG) and not Path(s).exists()]
        if missing:
            download('https://argos-net.com/v1/translate-en_ru-1_9.argosmodel',tmp/'m.zip','591D743AE103752B88FFC38785C50421320F4EFF93C8967E0D3D2E14D4E27811')
            with zipfile.ZipFile(tmp/'m.zip') as z:
                for s in missing:copy(z.open(s),s)
        if not Path('words.json').exists():
            download('https://download.freedict.org/dictionaries/eng-rus/2026.12.07/freedict-eng-rus-2026.12.07.src.tar.xz',tmp/'words.tar.xz','6CABF613395053F8031FAAF0710BECA5B295EC890388394BEA7A0F34C2E7B7F9')
            with tarfile.open(tmp/'words.tar.xz') as t:copy(t.extractfile('eng-rus/eng-rus.tei'),tmp/'dictionary/eng-rus/eng-rus.tei')
            subprocess.run([sys.executable,str(Path('makelex.py').resolve())],cwd=tmp,check=True)
            shutil.copyfile(tmp/'words.json','words.json')
    for s,sha in FILES.items():check(s,sha)
    for folder in ('model',ARG):
        for p in Path(folder).rglob('*'):
            if p.is_symlink() or p.is_junction() or p.is_file() and p.as_posix() not in FILES:raise ValueError('Unexpected input: '+str(p))
if __name__=='__main__':prepare()
