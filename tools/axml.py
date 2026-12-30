import struct, zipfile

RES_STRING_POOL=0x0001; RES_XML=0x0003
START=0x0102

def parse_pool(data, off):
    typ, hsz, size = struct.unpack_from('<HHI', data, off)
    assert typ==RES_STRING_POOL
    cnt, styc, flags, strstart, stysoff = struct.unpack_from('<IIIII', data, off+8)
    offsets=[struct.unpack_from('<I', data, off+28+i*4)[0] for i in range(cnt)]
    utf8 = bool(flags & 0x100)
    base = off + strstart
    strings=[]
    for o in offsets:
        p = base + o
        if utf8:
            l1 = data[p]; p+=1
            if l1 & 0x80: l1 = ((l1 & 0x7f)<<8) | data[p]; p+=1
            l2 = data[p]; p+=1
            if l2 & 0x80: l2 = ((l2 & 0x7f)<<8) | data[p]; p+=1
            s = data[p:p+l2].decode('utf-8','replace')
        else:
            l = struct.unpack_from('<H', data, p)[0]; p+=2
            if l & 0x8000: l = ((l & 0x7fff)<<16) | struct.unpack_from('<H', data, p)[0]; p+=2
            s = data[p:p+l*2].decode('utf-16-le','replace')
        strings.append(s)
    return dict(off=off, size=size, cnt=cnt, styc=styc, flags=flags, strings=strings, utf8=utf8, end=off+size)

def build_pool(pool, newstrings):
    # Styles are not carried through: refuse rather than silently drop them.
    if pool.get('styc'):
        raise SystemExit("error: the string pool carries %d style spans, which this "
                         "builder cannot reproduce" % pool['styc'])
    utf8=pool['utf8']; out=bytearray()
    offsets=[]; data=bytearray()
    for s in newstrings:
        offsets.append(len(data))
        # Length fields count UTF-16 code units, not Python characters: an astral
        # character (emoji) is one code point but two code units.
        u16 = len(s.encode('utf-16-le'))//2
        if utf8:
            b=s.encode('utf-8')
            # In UTF-8 mode the first field is the UTF-16 length, the second the
            # UTF-8 byte length.
            if u16>0x7f: data += bytes([0x80|((u16>>8)&0x7f), u16&0xff])
            else: data.append(u16)
            if len(b)>0x7f: data += bytes([0x80|((len(b)>>8)&0x7f), len(b)&0xff])
            else: data.append(len(b))
            data += b + b'\x00'
        else:
            b=s.encode('utf-16-le')
            if u16>0x7fff: data += struct.pack('<HH', 0x8000|((u16>>16)&0x7fff), u16&0xffff)
            else: data += struct.pack('<H', u16)
            data += b + b'\x00\x00'
    while len(data)%4: data += b'\x00'
    offs=b''.join(struct.pack('<I',o) for o in offsets)
    strstart=28+len(offs)
    size=strstart+len(data)
    out += struct.pack('<HHI', RES_STRING_POOL, 28, size)
    flags = pool['flags']
    if len(newstrings) > pool['cnt']:
        flags &= ~0x01  # SORTED_FLAG: appended strings are not in order
    out += struct.pack('<IIIII', len(newstrings), 0, flags, strstart, 0)
    out += offs + data
    return bytes(out)

def walk(data, pool):
    """yield (chunk_off, elem_name, [(attr_name, string_value_or_None)])"""
    pos = pool['end']
    total = struct.unpack_from('<I', data, 4)[0]
    while pos < total:
        typ, hsz, size = struct.unpack_from('<HHI', data, pos)
        if typ==START:
            nameIdx = struct.unpack_from('<I', data, pos+20)[0]
            acount = struct.unpack_from('<H', data, pos+28)[0]
            astart = struct.unpack_from('<H', data, pos+24)[0]
            attrs=[]
            for i in range(acount):
                a = pos+16+astart+i*20
                ns, nm, raw, vsize, res0, dtype, dval = struct.unpack_from('<IIIHBBI', data, a)
                attrs.append((nm, dtype, dval))
            yield (pos, nameIdx, attrs)
        pos += size
