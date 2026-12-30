import zipfile, struct, axml

SRC='models/1J6Jb6dmW7qg6aC8QEWPHCIakepXl4Z3Z.apk'
OLD='com.sec.android.app.myfiles'; NEW='com.moodahmad.filez.manager'
assert len(OLD)==len(NEW)==27
AUTH_MAP={'myfiles':'mYfiles','myfilesClipData':'mYfilesClipData',
 'myfilesSupportMaintenanceMode':'mYfilesSupportMaintenanceMode',
 'MyFilesKeywordCraftTest':'MFilesKeywordCraftTest2','MyFilesSearchCraftTest':'MFilesSearchCraftTest2',
 'com.samsung.android.sdk.ocr.resourcemanager':'com.samsung.android.sdk.ocr.resourcemanagex'}

man=bytearray(zipfile.ZipFile(SRC).read('AndroidManifest.xml'))
pool=axml.parse_pool(bytes(man), 8)
S=pool['strings']

def rename(s):
    if s==OLD: return NEW
    if s.startswith(OLD+'.'): return NEW + s[len(OLD):]
    if s in AUTH_MAP: return AUTH_MAP[s]
    return None

patches=[]   # (attr_data_offset, new_string_index)
new_strings=[]
idx_of={}
def add(s):
    if s not in idx_of:
        idx_of[s]=pool['cnt']+len(new_strings)
        new_strings.append(s)
    return idx_of[s]

for off, nameIdx, attrs in axml.walk(bytes(man), pool):
    elem=S[nameIdx]
    acount=struct.unpack_from('<H', man, off+28)[0]
    astart=struct.unpack_from('<H', man, off+24)[0]
    for i in range(acount):
        a=off+16+astart+i*20
        ns,nm,raw,vsize,res0,dtype,dval=struct.unpack_from('<IIIHBBI', man, a)
        if dtype!=0x03: continue
        an=S[nm]; val=S[dval]
        target=None
        if elem=='manifest' and an=='package':
            target=NEW
        elif elem=='provider' and an=='authorities':
            parts=[p.strip() for p in val.split(';')]
            newparts=[]
            for p in parts:
                r=rename(p)
                if r is None: newparts=None; break
                newparts.append(r)
            if newparts: target=';'.join(newparts)
        elif elem=='permission' and an=='name':
            r=rename(val)
            if r: target=r
        if target:
            patches.append((a+16, add(target)))

newpool=axml.build_pool(pool, S+new_strings)
delta=len(newpool)-pool['size']
out=bytearray()
out+=man[0:8]
out[4:8]=struct.pack('<I', struct.unpack_from('<I', man, 4)[0]+delta)
out+=newpool
out+=man[pool['end']:]
for off_new, idx in patches:
    struct.pack_into('<I', out, off_new+delta, idx)
open('/tmp/manifest_patched.bin','wb').write(out)
print("patches:", len(patches), "new strings:", len(new_strings), "delta:", delta)
