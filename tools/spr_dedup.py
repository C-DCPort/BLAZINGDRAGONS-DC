#!/usr/bin/env python3
"""Allège un HDSPR.DAT (format v3) sans toucher aux images :
  - pages identiques (même format, mêmes octets) : une seule copie, les morceaux pointent dessus ;
  - morceaux dont la page est entièrement transparente (marges comprises) : retirés.
Les pages sont renumérotées dans l'ordre de première utilisation (groupe par groupe, trame par trame), donc les pages
d'une animation restent contiguës et rangées dans l'ordre de lecture.
Usage : spr_dedup.py ENTREE.DAT SORTIE.DAT"""
import struct, sys

def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = open(src, 'rb').read()
    magic, ver, nact, nf, npc, npg, ng, data0, T = struct.unpack_from('<4sHHIIIIIH', d, 0)
    assert magic == b'BDHS' and ver == 3, 'HDSPR v3 attendu'
    PB = 2048 + (T // 2) ** 2
    groups = [struct.unpack_from('<HHHHII', d, 32 + i * 16) for i in range(ng)]

    def page(i): return d[data0 + i * PB: data0 + (i + 1) * PB]

    def transparent(pg, fmt):
        if fmt == 0: return False
        cb = struct.unpack_from('<1024H', pg, 0)
        used = set(pg[2048:])
        mask = 0x8000 if fmt == 1 else 0xF000
        return all((cb[c * 4 + k] & mask) == 0 for c in used for k in range(4))

    newpages, seen, blocks = [], {}, []
    npc2 = dropped = 0
    for gid, nfr, npcs, _, off, size in groups:
        fr = [struct.unpack_from('<HHBBHH', d, off + i * 10) for i in range(nfr)]
        pc = [struct.unpack_from('<IHHHHHH', d, off + nfr * 10 + i * 16) for i in range(npcs)]
        outp, outf = [], []
        for keyLo, first, n, _z, w, h in fr:
            start = len(outp)
            for p in pc[first:first + n]:
                fmt, pno = p[0] >> 30, p[0] & 0x3fffffff
                pg = page(pno)
                if transparent(pg, fmt): dropped += 1; continue
                k = (fmt, pg)
                if k not in seen: seen[k] = len(newpages); newpages.append(pg)
                outp.append(((fmt << 30) | seen[k],) + p[1:])
            outf.append((keyLo, start, len(outp) - start, 0, w, h))
        b = bytearray()
        for f in outf: b += struct.pack('<HHBBHH', *f)
        for p in outp: b += struct.pack('<IHHHHHH', *p)
        b += b'\0' * (-len(b) % 4)
        blocks.append((gid, nfr, len(outp), bytes(b))); npc2 += len(outp)
    tabsz = ng * 16
    off, gtab = 0, []
    for gid, nfr, np_, b in blocks: gtab.append((gid, nfr, np_, 0, 32 + tabsz + off, len(b))); off += len(b)
    head = (32 + tabsz + off + 2047) // 2048 * 2048
    out = bytearray(struct.pack('<4sHHIIIIIH', b'BDHS', 3, nact, nf, npc2, len(newpages), ng, head, T)); out += b'\0' * (32 - len(out))
    for g in gtab: out += struct.pack('<HHHHII', *g)
    for _, _, _, b in blocks: out += b
    out += b'\0' * (head - len(out))
    for pg in newpages: out += pg
    open(dst, 'wb').write(out)
    print('%s : %d -> %d pages (%d morceaux transparents retires), %.1f -> %.1f Mo'
          % (dst, npg, len(newpages), dropped, len(d) / 1048576, len(out) / 1048576))

main()
