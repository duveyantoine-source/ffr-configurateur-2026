"""Lecture d'un .msg Outlook sans dépendance (format OLE/CFB) : sujet, corps, pièces jointes."""
import struct, sys, os

def read_cfb(path):
    d = open(path, 'rb').read()
    assert d[:8] == bytes.fromhex('D0CF11E0A1B11AE1')
    ssz = 1 << struct.unpack_from('<H', d, 30)[0]
    mssz = 1 << struct.unpack_from('<H', d, 32)[0]
    nfat = struct.unpack_from('<I', d, 44)[0]
    dir_start = struct.unpack_from('<I', d, 48)[0]
    cutoff = struct.unpack_from('<I', d, 56)[0]
    minifat_start = struct.unpack_from('<I', d, 60)[0]
    difat_start = struct.unpack_from('<I', d, 68)[0]
    ndifat = struct.unpack_from('<I', d, 72)[0]
    difat = list(struct.unpack_from('<109I', d, 76))
    sec = lambda i: d[(i + 1) * ssz:(i + 2) * ssz]
    s = difat_start
    for _ in range(ndifat):
        b = sec(s); n = ssz // 4
        difat += list(struct.unpack_from('<%dI' % (n - 1), b)); s = struct.unpack_from('<I', b, ssz - 4)[0]
    fat = []
    for f in difat[:nfat]:
        fat += list(struct.unpack_from('<%dI' % (ssz // 4), sec(f)))
    def chain(st):
        out = []
        while st < 0xFFFFFFFA:
            out.append(st); st = fat[st]
        return out
    rd = lambda st: b''.join(sec(i) for i in chain(st))
    dirdata = rd(dir_start)
    ents = []
    for i in range(len(dirdata) // 128):
        e = dirdata[i * 128:(i + 1) * 128]
        nl = struct.unpack_from('<H', e, 64)[0]
        name = e[:max(nl - 2, 0)].decode('utf-16le', 'replace')
        typ = e[66]
        l, r, c = struct.unpack_from('<III', e, 68)
        st = struct.unpack_from('<I', e, 116)[0]; sz = struct.unpack_from('<Q', e, 120)[0]
        ents.append(dict(name=name, typ=typ, l=l, r=r, c=c, st=st, sz=sz))
    root = ents[0]
    ministream = rd(root['st']) if root['st'] < 0xFFFFFFFA else b''
    minifat = []
    if minifat_start < 0xFFFFFFFA:
        mf = rd(minifat_start); minifat = list(struct.unpack_from('<%dI' % (len(mf) // 4), mf))
    def readstream(e):
        if e['sz'] < cutoff:
            out = []; st = e['st']
            while st < 0xFFFFFFFA:
                out.append(ministream[st * mssz:(st + 1) * mssz]); st = minifat[st]
            return b''.join(out)[:e['sz']]
        return rd(e['st'])[:e['sz']]
    files = {}
    def walk(idx, prefix):
        if idx == 0xFFFFFFFF: return
        e = ents[idx]
        walk(e['l'], prefix); walk(e['r'], prefix)
        p = prefix + '/' + e['name']
        if e['typ'] == 2: files[p] = readstream(e)
        elif e['typ'] == 1: walk(e['c'], p)
    walk(root['c'], '')
    return files

def _txt(b):
    return b.decode("utf-16le", "replace") if b else ""


def lire_msg(path, dossier_pj=None):
    """Sujet, corps texte et pièces jointes d'un .msg Outlook (pièces écrites dans dossier_pj si fourni)."""
    f = read_cfb(path)
    pj = []
    for i in range(100):
        base = f"/__attach_version1.0_#{i:08X}/"
        if base + "__substg1.0_37010102" not in f:
            break
        nom = _txt(f.get(base + "__substg1.0_3707001F")) or _txt(f.get(base + "__substg1.0_3704001F")) or f"pj{i}"
        data = f[base + "__substg1.0_37010102"]
        if dossier_pj:
            os.makedirs(dossier_pj, exist_ok=True)
            open(os.path.join(dossier_pj, os.path.basename(nom)), "wb").write(data)
        pj.append({"nom": nom, "type": _txt(f.get(base + "__substg1.0_370E001F")), "octets": len(data)})
    return {"sujet": _txt(f.get("/__substg1.0_0037001F")), "corps": _txt(f.get("/__substg1.0_1000001F")),
            "pieces_jointes": pj}


if __name__ == "__main__":
    # python outils/lire_msg.py mail.msg [dossier_pieces_jointes]
    import json
    r = lire_msg(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(json.dumps(r, ensure_ascii=False, indent=1))
