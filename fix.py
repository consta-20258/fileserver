import requests
url="https://raw.githubusercontent.com/silavwe24/fileserver/main/app.py"
try:
    r=requests.get(url, timeout=10)
    open('app.py','w').write(r.text)
    print("Downloaded from GitHub!")
except:
    print("GitHub not found, creating minimal version...")
    code=open('/data/data/com.termux/files/home/fileserver/app.py','r').read() if False else ""
