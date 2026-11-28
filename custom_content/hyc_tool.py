"""Tool to inspect, modify, and repack systemsetting.hyc, resourcetable.cfg, .bpa, and .emc."""
import hashlib
import struct
import urllib.parse
import xml.etree.ElementTree as ET
import zlib


class BinReader:
    def __init__(self, data: bytes):
        self.b = data
        self.p = 0

    def u16(self) -> int:
        v = struct.unpack_from(">H", self.b, self.p)[0]
        self.p += 2
        return v

    def i32(self) -> int:
        v = struct.unpack_from(">i", self.b, self.p)[0]
        self.p += 4
        return v

    def u32(self) -> int:
        v = struct.unpack_from(">I", self.b, self.p)[0]
        self.p += 4
        return v

    def f64(self) -> float:
        v = struct.unpack_from(">d", self.b, self.p)[0]
        self.p += 8
        return v

    def utf(self) -> str:
        n = self.u16()
        s = self.b[self.p : self.p + n].decode("utf-8")
        self.p += n
        return s


class BinWriter:
    def __init__(self):
        self.buf = bytearray()

    def i32(self, v: int):
        self.buf += struct.pack(">i", v)

    def u32(self, v: int):
        self.buf += struct.pack(">I", v)

    def f64(self, v: float):
        self.buf += struct.pack(">d", v)

    def utf(self, s: str):
        b = s.encode("utf-8")
        self.buf += struct.pack(">H", len(b)) + b


def raw_deflate(data: bytes) -> bytes:
    comp = zlib.compressobj(level=9, wbits=-15)
    return comp.compress(data) + comp.flush()


def raw_inflate(data: bytes) -> bytes:
    return zlib.decompress(data, -15)


def unpack_hyc(raw: bytes):
    dec = raw_inflate(raw)
    r = BinReader(dec)
    version = r.utf()
    sections = []
    while r.p < len(dec):
        tag = r.utf()
        ln = r.i32()
        sub = zlib.decompress(dec[r.p : r.p + ln])
        r.p += ln
        sections.append([tag, sub])
    return version, sections


def pack_hyc(version: str, sections) -> bytes:
    w = BinWriter()
    w.utf(version)
    for tag, sub in sections:
        w.utf(tag)
        sub_z = zlib.compress(sub, 9)
        w.i32(len(sub_z))
        w.buf += sub_z
    return raw_deflate(bytes(w.buf))


def parse_characters(b: bytes):
    r = BinReader(b)
    cnt = r.i32()
    groups = []
    for _ in range(cnt):
        cid = r.i32()
        sub_cnt = r.i32()
        items = []
        for _ in range(sub_cnt):
            items.append({
                "id": r.i32(),
                "name": r.utf(),
                "type": r.i32(),
                "titleMin": r.i32(),
                "titleMax": r.i32(),
                "regularAttack": r.utf(),
                "criticalAttack": r.utf(),
                "hitEffectId": r.utf(),
                "protrait": r.utf(),
                "skillHeader": r.utf(),
                "step": r.i32(),
                "resIndex": r.utf(),
            })
        groups.append((cid, items))
    assert r.p == len(b)
    return groups


def encode_characters(groups) -> bytes:
    w = BinWriter()
    w.i32(len(groups))
    for cid, items in groups:
        w.i32(cid)
        w.i32(len(items))
        for it in items:
            w.i32(it["id"])
            w.utf(it["name"])
            w.i32(it["type"])
            w.i32(it["titleMin"])
            w.i32(it["titleMax"])
            w.utf(it["regularAttack"])
            w.utf(it["criticalAttack"])
            w.utf(it["hitEffectId"])
            w.utf(it["protrait"])
            w.utf(it["skillHeader"])
            w.i32(it["step"])
            w.utf(it["resIndex"])
    return bytes(w.buf)


def parse_roles(b: bytes):
    r = BinReader(b)
    cnt = r.i32()
    roles = []
    for _ in range(cnt):
        d = {
            "id": r.i32(),
            "characterId": r.i32(),
            "name": r.utf(),
            "type": r.i32(),
            "major": r.i32(),
            "attackWay": r.i32(),
            "initLevel": r.i32(),
            "strength": r.u32(),
            "strengthIncrease": r.f64(),
            "ninjutsu": r.u32(),
            "ninjutsuIncrease": r.f64(),
            "magic": r.u32(),
            "magicIncrease": r.f64(),
            "currentHP": r.u32(),
            "maxHP": r.u32(),
            "hpIncrease": r.f64(),
            "currentChakra": r.u32(),
            "maxChakra": r.u32(),
            "chakraRecover": r.u32(),
            "speed": r.u32(),
            "speedIncrease": r.f64(),
            "hitRate": r.u32(),
            "dodgeRate": r.u32(),
            "criticalRate": r.u32(),
            "criticalDamage": r.u32(),
            "toughness": r.u32(),
            "puncture": r.u32(),
            "blockRate": r.u32(),
            "blockReduce": r.u32(),
            "counterAttackRate": r.u32(),
            "counterAttackDamage": r.u32(),
            "interveneRate": r.u32(),
            "interveneReduce": r.u32(),
            "fireRate": r.u32(),
            "buffBlockRate": r.u32(),
            "skillId": r.i32(),
            "maxTitleId": r.i32(),
            "initTitleId": r.i32(),
            "antiBuffs": r.i32(),
            "antiCounterAttackRate": r.i32(),
            "sex": r.u32(),
        }
        tcnt = r.i32()
        d["talentSkills"] = [r.i32() for _ in range(tcnt)]
        d["desc"] = r.utf()
        roles.append(d)
    assert r.p == len(b)
    return roles


def encode_roles(roles) -> bytes:
    w = BinWriter()
    w.i32(len(roles))
    for d in roles:
        w.i32(d["id"])
        w.i32(d["characterId"])
        w.utf(d["name"])
        w.i32(d["type"])
        w.i32(d["major"])
        w.i32(d["attackWay"])
        w.i32(d["initLevel"])
        w.u32(d["strength"])
        w.f64(d["strengthIncrease"])
        w.u32(d["ninjutsu"])
        w.f64(d["ninjutsuIncrease"])
        w.u32(d["magic"])
        w.f64(d["magicIncrease"])
        w.u32(d["currentHP"])
        w.u32(d["maxHP"])
        w.f64(d["hpIncrease"])
        w.u32(d["currentChakra"])
        w.u32(d["maxChakra"])
        w.u32(d["chakraRecover"])
        w.u32(d["speed"])
        w.f64(d["speedIncrease"])
        w.u32(d["hitRate"])
        w.u32(d["dodgeRate"])
        w.u32(d["criticalRate"])
        w.u32(d["criticalDamage"])
        w.u32(d["toughness"])
        w.u32(d["puncture"])
        w.u32(d["blockRate"])
        w.u32(d["blockReduce"])
        w.u32(d["counterAttackRate"])
        w.u32(d["counterAttackDamage"])
        w.u32(d["interveneRate"])
        w.u32(d["interveneReduce"])
        w.u32(d["fireRate"])
        w.u32(d["buffBlockRate"])
        w.i32(d["skillId"])
        w.i32(d["maxTitleId"])
        w.i32(d["initTitleId"])
        w.i32(d["antiBuffs"])
        w.i32(d["antiCounterAttackRate"])
        w.u32(d["sex"])
        w.i32(len(d["talentSkills"]))
        for ts in d["talentSkills"]:
            w.i32(ts)
        w.utf(d["desc"])
    return bytes(w.buf)


def parse_recruits(b: bytes):
    r = BinReader(b)
    cnt = r.i32()
    items = []
    for _ in range(cnt):
        items.append({
            "id": r.i32(),
            "price": r.i32(),
            "needTitle": r.i32(),
            "friendship": r.i32(),
            "friendlyJustice": r.i32(),
            "friendlyEvil": r.i32(),
            "needVip": r.i32(),
            "needTask": r.i32(),
            "needInstance": r.i32(),
        })
    assert r.p == len(b)
    return items


def encode_recruits(items) -> bytes:
    w = BinWriter()
    w.i32(len(items))
    for d in items:
        for k in (
            "id", "price", "needTitle", "friendship",
            "friendlyJustice", "friendlyEvil", "needVip", "needTask", "needInstance",
        ):
            w.i32(d[k])
    return bytes(w.buf)


def parse_skills(b: bytes):
    r = BinReader(b)
    cnt = r.i32()
    items = []
    for _ in range(cnt):
        d = {
            "id": r.i32(),
            "name": r.utf(),
            "icon": r.utf(),
            "attackType": r.i32(),
            "actionIndex": r.i32(),
            "damageType": r.i32(),
            "targetType": r.i32(),
            "targetScope": r.i32(),
            "desc": r.utf(),
            "set": r.i32(),
        }
        bcnt = r.i32()
        d["buffs"] = [
            {"rate": r.i32(), "target": r.i32(), "id": r.i32()}
            for _ in range(bcnt)
        ]
        items.append(d)
    assert r.p == len(b)
    return items


def encode_skills(items) -> bytes:
    w = BinWriter()
    w.i32(len(items))
    for d in items:
        w.i32(d["id"])
        w.utf(d["name"])
        w.utf(d["icon"])
        w.i32(d["attackType"])
        w.i32(d["actionIndex"])
        w.i32(d["damageType"])
        w.i32(d["targetType"])
        w.i32(d["targetScope"])
        w.utf(d["desc"])
        w.i32(d["set"])
        w.i32(len(d["buffs"]))
        for bf in d["buffs"]:
            w.i32(bf["rate"])
            w.i32(bf["target"])
            w.i32(bf["id"])
    return bytes(w.buf)


ENCODE_URI_SAFE = ";,/?:@&=+$-_.!~*'()#"


def build_bpa(anim_xml: str, texture_xml: str, png_bytes: bytes) -> bytes:
    """Pack animation XML + texture atlas XML + PNG image bytes into a .bpa file."""
    anim_enc = urllib.parse.quote(anim_xml, safe=ENCODE_URI_SAFE).encode("utf-8")
    tex_enc = urllib.parse.quote(texture_xml, safe=ENCODE_URI_SAFE).encode("utf-8")

    entry = bytearray()
    entry += struct.pack(">I", len(tex_enc)) + tex_enc
    entry += struct.pack(">I", len(png_bytes)) + png_bytes

    tex_blk = bytearray()
    tex_blk += struct.pack(">B", 1)  # 1 texture atlas
    tex_blk += struct.pack(">I", len(entry)) + entry

    out = bytearray()
    out += struct.pack(">I", len(anim_enc)) + anim_enc
    out += struct.pack(">I", len(tex_blk)) + tex_blk
    return raw_deflate(bytes(out))


def build_emc(
    effect_id: str,
    edb: str,
    char_id: int,
    res_name: str,
    action: str = "skill_0_Res",
    hit_frame: int = 2,
    is_near: int = 0,
    fps: int = 12,
) -> bytes:
    """Build a minimal .emc skill binding file (no extra effect layers required or linking existing effect)."""
    zeros = ",".join(["0"] * 10)
    ones = ",".join(["1"] * 10)
    bms = ",".join(["5"] * 10)
    frames_xml = "".join(
        f'<phaseFrame cframe="{i}" tpmX="0" tpmY="0" tpmAlpha="1"/>'
        for i in range(6)
    )
    xml = (
        f'<emc id="{effect_id}" edb="{edb}" charID="{char_id}" titleMin="0" '
        f'resName="{res_name}" action="{action}" hitFrame="{hit_frame}" isNear="{is_near}">'
        f'<phase id="0" fps="{fps}" x="0" y="0" scaleX="1" scaleY="1" rotate="0" alpha="1" '
        f'numLevels="1" levelX="{zeros}" levelY="{zeros}" levelscaleX="{ones}" levelscaleY="{ones}" '
        f'levelRotate="{zeros}" levelAlpha="{ones}" levelBlendMode="{bms}" levelPos="{ones}" levelLoop="{zeros}">'
        f'{frames_xml}</phase></emc>'
    )
    xml_enc = urllib.parse.quote(xml, safe=ENCODE_URI_SAFE).encode("utf-8")
    w = BinWriter()
    w.utf("EMP format is a project for EffectMaker. please use EffectMaker Explorer to view.")
    w.buf += b"\x00"
    inner = struct.pack(">i", len(xml_enc)) + xml_enc
    w.buf += raw_deflate(inner)
    return bytes(w.buf)


def parse_forges(b: bytes):
    r = BinReader(b)
    cnt = r.i32()
    forges = []
    for _ in range(cnt):
        eid = r.i32()
        cost = r.i32()
        mcnt = r.i32()
        mats = [(r.i32(), r.i32()) for _ in range(mcnt)]
        forges.append({"equipId": eid, "cost": cost, "materials": mats})
    levels_tail = b[r.p:]
    return forges, levels_tail


def encode_forges(forges, levels_tail: bytes) -> bytes:
    w = BinWriter()
    w.i32(len(forges))
    for fg in forges:
        w.i32(fg["equipId"])
        w.i32(fg["cost"])
        w.i32(len(fg["materials"]))
        for mid, mcnt in fg["materials"]:
            w.i32(mid)
            w.i32(mcnt)
    w.buf += levels_tail
    return bytes(w.buf)


def parse_suits_and_tail(b: bytes):
    r = BinReader(b)
    scnt = r.i32()
    suits = []
    for _ in range(scnt):
        sid = r.i32()
        sname = r.utf()
        stcnt = r.i32()
        stocks = []
        for _ in range(stcnt):
            pcnt = r.i32()
            ecnt = r.i32()
            effs = []
            for _ in range(ecnt):
                et = r.i32()
                ev = r.i32()
                eth = r.b[r.p]
                r.p += 1
                effs.append({"type": et, "value": ev, "isThousandth": eth})
            stocks.append({"count": pcnt, "effects": effs})
        suits.append({"id": sid, "name": sname, "stocks": stocks})
    tail = b[r.p:]
    return suits, tail


def encode_suits_and_tail(suits, tail: bytes) -> bytes:
    w = BinWriter()
    w.i32(len(suits))
    for s in suits:
        w.i32(s["id"])
        w.utf(s["name"])
        w.i32(len(s["stocks"]))
        for st in s["stocks"]:
            w.i32(st["count"])
            w.i32(len(st["effects"]))
            for ef in st["effects"]:
                w.i32(ef["type"])
                w.i32(ef["value"])
                w.buf.append(ef["isThousandth"])
    w.buf += tail
    return bytes(w.buf)


def encode_equipment_item(d: dict) -> bytes:
    """Encode one classTag=1 Equipment entry matching verified 1122..1822 byte layout."""
    w = BinWriter()
    w.i32(1)  # classTag = 1 (Equipment)
    w.utf(d["icon"])
    w.i32(d["id"])
    w.i32(d["levelLimit"])
    w.utf(d["name"])
    w.utf(d.get("desc", "Trang bị"))
    w.i32(d.get("type", 2))
    w.buf.append(d.get("canSell", 1))
    w.i32(d.get("sellSiller", 5000))
    w.i32(d.get("stackCount", 1))
    w.buf.append(d.get("isExpendable", 0))
    w.buf.append(d.get("canShow", 1))
    w.i32(d["quality"])
    w.i32(d.get("price", 0))
    w.i32(d.get("vipLimit", 0))
    w.i32(d["suitId"])
    w.i32(d.get("intensifyId", d["quality"]))
    w.i32(d.get("strengthenLevel", 0))
    w.i32(d["equipType"])
    w.i32(d["majorLimit"])
    w.i32(d.get("additiveGroup", 3))
    w.i32(d.get("additiveFieldId", d["suitId"]))
    w.i32(d.get("duration", 0))
    attrs = d["attrs"]
    w.i32(len(attrs))
    for at, av in attrs:
        w.i32(at)
        w.i32(av)
        w.i32(0)
    return bytes(w.buf)


def append_equipments_to_item_collection(b: bytes, new_equips: list) -> bytes:
    """Append new Equipment records cleanly to ItemCollection and increment totalItems."""
    orig_cnt = struct.unpack_from(">i", b, 0)[0]
    new_cnt = orig_cnt + len(new_equips)
    out = bytearray(struct.pack(">i", new_cnt))
    out += b[4:]
    for eq in new_equips:
        out += encode_equipment_item(eq)
    return bytes(out)


def sha1_hex(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2 and sys.argv[1] == "--verify-hyc":
        raw = open(sys.argv[2], "rb").read()
        ver, secs = unpack_hyc(raw)
        for tag, sub in secs:
            sec_name = tag.split("::")[-1]
            if sec_name == "CharacterDataCollection":
                assert encode_characters(parse_characters(sub)) == sub
            elif sec_name == "RoleDataCollection":
                assert encode_roles(parse_roles(sub)) == sub
            elif sec_name == "RecruitRuleCollection":
                assert encode_recruits(parse_recruits(sub)) == sub
            elif sec_name == "BattleSkillCollection":
                assert encode_skills(parse_skills(sub)) == sub
            elif sec_name == "ForgeCollection":
                fg, lt = parse_forges(sub)
                assert encode_forges(fg, lt) == sub
            elif sec_name == "EquipmentSuitCollection":
                st, tl = parse_suits_and_tail(sub)
                assert encode_suits_and_tail(st, tl) == sub
            elif sec_name == "ItemCollection":
                # Byte-for-byte check against equip 1122
                p1122 = sub.find(b"hy_icon_item_wapon_123")
                raw_1122 = sub[p1122 - 6 : p1122 - 6 + 157]
                enc_1122 = encode_equipment_item({
                    "icon": "hy_icon_item_wapon_123",
                    "id": 1122,
                    "levelLimit": 100,
                    "name": "Chí trăn-trời rung đất lỡ",
                    "desc": "Vũ khí",
                    "type": 2,
                    "canSell": 1,
                    "sellSiller": 5000,
                    "stackCount": 1,
                    "isExpendable": 0,
                    "canShow": 1,
                    "quality": 6,
                    "price": 0,
                    "vipLimit": 0,
                    "suitId": 1006,
                    "intensifyId": 6,
                    "strengthenLevel": 0,
                    "equipType": 10,
                    "majorLimit": 1,
                    "additiveGroup": 3,
                    "additiveFieldId": 1006,
                    "duration": 0,
                    "attrs": [(10, 8000)],
                })
                assert enc_1122 == raw_1122, f"1122 mismatch: {len(enc_1122)} vs {len(raw_1122)}"
        repacked = pack_hyc(ver, secs)
        ver2, secs2 = unpack_hyc(repacked)
        assert ver == ver2 and secs == secs2
        print(f"hyc_tool.py round-trip + equip/suit/forge verified OK! ver={ver}, sections={len(secs)}, orig={len(raw)}, repacked={len(repacked)}")
