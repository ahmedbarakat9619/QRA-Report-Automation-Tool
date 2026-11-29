"""Decoder for SAFETI 9 persisted result objects (RiskObjectInfoPersistence/persistedObjects.sqlite3).

Layout: int32 field_count | u8 len + class name | fields...
Field : u8 len + name | int32 count | values (count x float64 or int32, or opaque) | b'\\x00\\x01\\x01' separator
"""
import struct, re
_ID = re.compile(rb'[A-Za-z_][A-Za-z0-9_]*\Z')
_SEP = b'\x00\x01\x01'

def _next_field(d, p):
    """Position of the next separator that is followed by a valid length-prefixed field name."""
    q = d.find(_SEP, p)
    while q != -1:
        if q + 4 < len(d):
            L = d[q + 3]
            name = d[q + 4:q + 4 + L]
            if 2 <= L <= 64 and len(name) == L and _ID.match(name) and q + 8 + L <= len(d):
                return q
        q = d.find(_SEP, q + 1)
    return -1

def decode(d):
    L = d[4]; cls = d[5:5 + L].decode('latin1'); p = 5 + L
    fields = {}
    while p < len(d):
        L = d[p]; name = d[p + 1:p + 1 + L].decode('latin1'); p += 1 + L
        cnt = struct.unpack_from('<i', d, p)[0]; p += 4
        q = _next_field(d, p)
        end = q if q != -1 else len(d)
        raw = d[p:end]
        if raw.endswith(_SEP) and q == -1: raw = raw[:-3]
        if cnt > 0 and len(raw) == 8 * cnt:   val = list(struct.unpack(f'<{cnt}d', raw))
        elif cnt > 0 and len(raw) == 4 * cnt: val = list(struct.unpack(f'<{cnt}i', raw))
        elif cnt > 0 and len(raw) == 8 * cnt + 1 or len(raw) == 4 * cnt + 1: val = raw  # opaque
        else: val = raw
        fields[name] = val
        if q == -1: break
        p = q + 3
    return cls, fields
