# -*- coding: utf-8 -*-
"""
============================================================
 架空書籍 100冊 生成スクリプト
------------------------------------------------------------
 使い方
   1. 下の【設定】のパスを自分の環境に書き換える
   2. Blender の Scripting タブに貼り付けて [実行] (Alt+P)
   3. "Books" コレクションに book_001 〜 book_100 が並ぶ
============================================================
"""

import os
import json
import random

try:
    import bpy
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False     # テスト時はジオメトリ計算だけ使える

# ============================================================
# 【設定】ふだん触るのはこのブロックだけ
# ============================================================

# --- パス（Windowsは r"..." のまま書けばOK、\ のエスケープ不要）---
ATLAS_PATH    = r""
BOOKS_JSON    = r""   # 無ければ "" でOK
UV_TABLE_JSON = ""      # ツールが出した uv_table.json を使うならパス。入れると最優先

# --- 動作 ---
ONLY_ID              = 0      # 0=全100冊 / 1〜100=その1冊だけ作る（UV検品用）
CLEAR_EXISTING       = True   # 実行のたびに前回ぶんを消して作り直す
APPEND_TITLE_TO_NAME = True   # オブジェクト名にタイトルを付ける（books.jsonがある時のみ）

# ============================================================
# 【厚み】本の背の厚さ
# ============================================================
# 決まり方は「上にあるものほど強い」の3段構え:
#   ① THICKNESS_BY_ID     … 「この1冊だけ、この厚さ」（冊の番号で指定）
#   ② THICKNESS_BY_SERIES … 「このシリーズはみんな、この厚さ」
#   ③ BOOK_D_MM           … どれにも当てはまらない冊の標準
# 最後に THICKNESS_JITTER_MM のゆらぎがそっと足されます（0でオフ）。
#
# 目安（数字はミリ。1円玉の直径が20mmです）:
#     6mm = 薄い読み物   10mm = 150ページくらいのふつうの本
#    16mm = 読みごたえ   22mm = 辞書の風格

BOOK_D_MM = 10.0              # ③ 標準の厚み

THICKNESS_BY_SERIES = {       # ② シリーズ単位。使う行だけ # を外して調整
    # "TECH_HARD":    16.0,   # 例: 分厚い攻略本シリーズをまとめて厚く
    # "BUNGEI_SHIRO":  8.0,   # 例: 文芸を心もち薄く
}

THICKNESS_BY_ID = {           # ① 1冊単位。いちばん強い
    # 13: 22.0,               # 例: 「軽量化大全」だけ辞書なみに
}

THICKNESS_JITTER_MM = 0.0     # 全冊にかかる自然なばらつき（±mm）

# ============================================================
# 【背のシャープ化】厚い本の背をボケさせない 
# ============================================================
# 本を標準(10mm)より厚くすると、背の絵は横に引き伸ばされてぼやけます。
# そこで背の面をこっそり縦3枚に分けて、
#     まんなか = 10mmぶんは、アトラスの絵をそのままの密度で貼る(シャープ)
#     両はじ   = 増えたぶんは、背のいちばん端の色を横に伸ばして埋める
# という貼り方をします。ゲームUIの「3スライス」と同じ考え方です。
#
#   ・帯や色ベタのような「横いっぱいの模様」は端の色にも写っているので、
#     太った背にもちゃんと続いて見えます
#   ・タイトルの文字やロゴは中央に残るので、まったくボケません
#   ・アトラス画像とUVテーブルは一切いじりません(既存の貼り物と共存できます)
#

SPINE_SHARP          = True   # False にすると従来どおりの単純な引き伸ばし
SPINE_NATIVE_MM      = 10.0   # 背の絵が「等倍」で見える厚み(アトラスの設計値)
SPINE_SHARP_START_MM = 0.8    # 標準からこの値を超えて厚い冊だけ3枚貼りにする
                              # (0.8mmまでの伸びは目で見えないため)
SPINE_EDGE_PICK_PX   = 1.0    # 端の色を、背の端から何px内側で拾うか。
                              # 0だと隣マスの色が混ざる恐れがあるので1のまま推奨

# --- 微調整 ---
UV_INSET_PX  = 0.0    # UVを内側に詰める量。遠景でにじむなら 0.5
EDGE_ROTATE  = False  # 小口・天地の紙目の向きが変なら True

# --- 仮置きレイアウト（あとで手動で並べ替える前提の作業用）---
ROW_LENGTH   = 25     # 1列あたり何冊並べるか
ROW_PITCH_MM = 300.0  # 列と列の間隔
GAP_MM       = 0.5    # 仮置き時の本と本のすきま

# ============================================================
# 【仕様】判型を変えないかぎり触らない
# ============================================================

# 判型（実寸 mm）。厚みは上の【厚み】ブロックで決める
BOOK_W_MM = 182.0     # 幅   B5
BOOK_H_MM = 257.0     # 高さ B5

# アトラス（px）
ATLAS          = 4096
COLS, ROWS     = 12, 9
CELL_W, CELL_H = 341, 455
PAD, GAP_PX    = 4, 2
COVER_W        = 313
COVER_H        = 442
SPINE_W        = 17

SLOT_BACK = 100       # 共有・裏表紙のマス（社別マスが無い冊の受け皿）
SLOT_EDGE = 101       # 共有・小口/天地のマス

# 社別・裏表紙のマス。HTMLツール側の BACK_SLOTS / SERIES_BACK と一致させる
BACK_SLOT_BY_SERIES = {
    "TECH_FIELD": 102, "TECH_NYUMON": 102,        # 観測社
    "TECH_HARD": 103,                             # 夜学社
    "EN_YELLOW": 104, "EN_GEO": 104, "EN_CLASSIC": 104,   # Bramwell & Hale
    "BIZ_DON": 105, "BIZ_FOIL": 105,              # 一灯出版
    "BUNGEI_SHIRO": 106, "BUNGEI_LAND": 106,      # 汀書房
    "DOJIN_BETA": 107, "DOJIN_POP": 107,          # 同人（印刷所クレジット）
}

BOOK_COUNT = 100

# 洋書（左綴じ）のシリーズ。表1が反対側の面に付く
WESTERN_SERIES = {"EN_YELLOW", "EN_GEO", "EN_CLASSIC"}

COLL_NAME = "Books"
MAT_NAME  = "M_BookAtlas"

MM = 0.001            # mm → Blenderのメートル


# ============================================================
# 厚みの決定
# ============================================================

def thickness_mm(bid, series):
    """①冊指定 → ②シリーズ指定 → ③標準 の順で厚みを決め、ゆらぎを足す"""
    d = THICKNESS_BY_ID.get(bid)
    if d is None:
        d = THICKNESS_BY_SERIES.get(series)
    if d is None:
        d = BOOK_D_MM
    if THICKNESS_JITTER_MM > 0.0:
        d += random.Random(bid).uniform(-1.0, 1.0) * THICKNESS_JITTER_MM
    return max(1.0, d)   # 念のため1mm未満にはしない


# ============================================================
# UV計算
# ============================================================

def cell_origin(index):
    """マス番号 → マス左上の px 座標（画像は左上原点）"""
    return (index % COLS) * CELL_W, (index // COLS) * CELL_H


def px_to_uv(x, y, w, h):
    """px矩形（左上原点）→ UV矩形（左下原点）。v軸の反転はここ1か所だけ"""
    i = UV_INSET_PX
    x, y, w, h = x + i, y + i, w - i * 2, h - i * 2
    u0 = x / ATLAS
    u1 = (x + w) / ATLAS
    v1 = 1.0 - y / ATLAS
    v0 = 1.0 - (y + h) / ATLAS
    return (u0, v0, u1, v1)


def cover_rect(index):
    X, Y = cell_origin(index)
    return px_to_uv(X + PAD, Y + PAD, COVER_W, COVER_H)


def spine_rect(index):
    X, Y = cell_origin(index)
    return px_to_uv(X + PAD + COVER_W + GAP_PX, Y + PAD, SPINE_W, COVER_H)


def back_rect_for(series):
    """seriesに応じた社別・裏表紙のUV。未知のseriesは共有マスに落とす"""
    return cover_rect(BACK_SLOT_BY_SERIES.get(series, SLOT_BACK))


def load_uv_table(path):
    """uv_table.json があればそれを正とする。無ければ None"""
    if not path or not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    table = {}
    for b in d.get("books", []):
        c, s = b["cover"], b["spine"]
        bk = b.get("back")   # v1.2 のツールは冊ごとの back を書き出す
        table[int(b["id"])] = (
            (c["u0"], c["v0"], c["u1"], c["v1"]),
            (s["u0"], s["v0"], s["u1"], s["v1"]),
            (bk["u0"], bk["v0"], bk["u1"], bk["v1"]) if bk else None,
        )
    sh = d.get("shared", {})

    def _r(key, fallback):
        v = sh.get(key)
        if not v:
            return fallback
        return (v["u0"], v["v0"], v["u1"], v["v1"])

    shared = (
        _r("back", cover_rect(SLOT_BACK)),
        _r("edge", cover_rect(SLOT_EDGE)),
    )
    print("[books] uv_table.json を使用: %d冊" % len(table))
    return table, shared


# ============================================================
# ジオメトリ
# ============================================================

def book_geometry(w, h, d, cov, spn, back, edge, japanese=True):
    """
    本1冊ぶんの (頂点, 面, 面ごとUV, 3枚貼りしたか) を返す。

    ローカル座標の約束
      X = 厚み方向（背表紙を手前に向けて棚に挿したとき、左右）
      Y = 幅方向  （-Y が背表紙、+Y が小口）
      Z = 高さ    （原点は本の底面の中心。Z=0の床に置くとぴったり立つ）

    背のシャープ化:
      厚みが SPINE_NATIVE_MM を十分超える冊は、X方向に3分割した
      リング構造で作る。まんなかの区間は背UVを丸ごと、両はじの区間は
      背の端1px内側の色を「幅ゼロUV」で貼る(=均一な色として伸びる)。
      分割線は 地・天・小口の面にも通すので、T字接合は生まれない。
      それらの面のUVは比例配分なので、見た目は従来と変わらない。
    """
    hx = d * 0.5
    ya, yb = -w * 0.5, w * 0.5      # ya = 背側 / yb = 小口側
    z0, z1 = 0.0, h

    su0, sv0, su1, sv1 = spn
    native = SPINE_NATIVE_MM * MM
    sliced = SPINE_SHARP and d > native + SPINE_SHARP_START_MM * MM

    if sliced:
        cxm = native * 0.5
        xs = [-hx, -cxm, cxm, hx]
        eps = SPINE_EDGE_PICK_PX / ATLAS
        uL, uR = su0 + eps, su1 - eps
        seg_su = [(uL, uL), (su0, su1), (uR, uR)]   # 端は幅ゼロUV=均一な色
    else:
        xs = [-hx, hx]
        seg_su = [(su0, su1)]

    # リングごとに4頂点: A=背側下 B=小口側下 C=小口側上 D=背側上
    verts = []
    for xi in xs:
        verts += [(xi, ya, z0), (xi, yb, z0), (xi, yb, z1), (xi, ya, z1)]
    A = lambda i: 4 * i
    B = lambda i: 4 * i + 1
    C = lambda i: 4 * i + 2
    D = lambda i: 4 * i + 3
    a_of = [(xi + hx) / (2 * hx) for xi in xs]   # 天地・小口用の比例位置 0..1

    eu0, ev0, eu1, ev1 = edge

    def E(a, b):
        """小口・天地用。a,b は 0..1"""
        if EDGE_ROTATE:
            a, b = b, a
        return (eu0 + (eu1 - eu0) * a, ev0 + (ev1 - ev0) * b)

    cu0, cv0, cu1, cv1 = cov
    bu0, bv0, bu1, bv1 = back
    # 和書（右綴じ）は表1が -X 側、洋書（左綴じ）は +X 側に付く
    front = (cu0, cv0, cu1, cv1)
    rear = (bu0, bv0, bu1, bv1)
    mu0, mv0, mu1, mv1 = front if japanese else rear
    pu0, pv0, pu1, pv1 = rear if japanese else front

    faces, uvs = [], []
    last = len(xs) - 1

    # -X面（-X から見ると右手が -Y ＝ 背側）
    faces.append((A(0), D(0), C(0), B(0)))
    uvs.append([(mu1, mv0), (mu1, mv1), (mu0, mv1), (mu0, mv0)])
    # +X面（+X から見ると右手が +Y ＝ 小口側）
    faces.append((A(last), B(last), C(last), D(last)))
    uvs.append([(pu0, pv0), (pu1, pv0), (pu1, pv1), (pu0, pv1)])

    for i in range(last):
        j = i + 1
        a0, a1 = a_of[i], a_of[j]
        ua, ub = seg_su[i]
        # 地（下）
        faces.append((A(i), B(i), B(j), A(j)))
        uvs.append([E(a0, 0), E(a0, 1), E(a1, 1), E(a1, 0)])
        # 天（上）
        faces.append((D(i), D(j), C(j), C(i)))
        uvs.append([E(a0, 0), E(a1, 0), E(a1, 1), E(a0, 1)])
        # 背（-Y から見て +X が画像の右。和洋とも共通）
        faces.append((A(i), A(j), D(j), D(i)))
        uvs.append([(ua, sv0), (ub, sv0), (ub, sv1), (ua, sv1)])
        # 小口
        faces.append((B(j), B(i), C(i), C(j)))
        uvs.append([E(a1, 0), E(a0, 0), E(a0, 1), E(a1, 1)])

    return verts, faces, uvs, sliced


# ============================================================
# メッシュ生成（bpy側）
# ============================================================

def build_book_mesh(name, w, h, d, cov, spn, back, edge, japanese=True):
    verts, faces, face_uvs, sliced = book_geometry(w, h, d, cov, spn, back, edge, japanese)

    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()

    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for k, li in enumerate(poly.loop_indices):
            uvl.data[li].uv = face_uvs[poly.index][k]

    me.validate()
    me.update()
    return me, sliced


# ============================================================
# マテリアル / コレクション
# ============================================================

def get_material():
    mat = bpy.data.materials.get(MAT_NAME)
    if mat:
        return mat

    mat = bpy.data.materials.new(MAT_NAME)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-420, 320)
    tex.interpolation = "Linear"
    tex.extension = "CLIP"

    if ATLAS_PATH and os.path.isfile(ATLAS_PATH):
        tex.image = bpy.data.images.load(ATLAS_PATH, check_existing=True)
    else:
        print("[books] 警告: アトラス画像が見つかりません → %s" % ATLAS_PATH)
        print("[books]        後から画像ノードに読み込めば全冊に反映されます")

    if bsdf:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.55
    return mat


def get_collection():
    coll = bpy.data.collections.get(COLL_NAME)
    if coll is None:
        coll = bpy.data.collections.new(COLL_NAME)
        bpy.context.scene.collection.children.link(coll)
    return coll


def clear_collection(coll):
    meshes = []
    for ob in list(coll.objects):
        if ob.type == "MESH":
            meshes.append(ob.data)
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in meshes:
        if me.users == 0:
            bpy.data.meshes.remove(me)


def load_books_json(path):
    if not path or not os.path.isfile(path):
        print("[books] books.json なし。タイトル・綴じ方向・裏表紙は既定値で作ります")
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = data.get("books", [])
    out = {}
    for b in data:
        out[int(b["id"])] = b
    print("[books] books.json を読み込み: %d冊" % len(out))
    return out


def safe_name(s, limit=40):
    for ch in '\\/:*?"<>|.':
        s = s.replace(ch, "")
    s = s.replace(" ", "_").replace("\u3000", "_").strip("_")
    return s[:limit]


# ============================================================
# 本体
# ============================================================

def main():
    books = load_books_json(BOOKS_JSON)
    ext = load_uv_table(UV_TABLE_JSON)
    ext_table, ext_shared = ext if ext else (None, None)

    if ext_shared:
        shared_back_uv, edge_uv = ext_shared
    else:
        shared_back_uv = cover_rect(SLOT_BACK)
        edge_uv = cover_rect(SLOT_EDGE)

    coll = get_collection()
    if CLEAR_EXISTING:
        clear_collection(coll)
    mat = get_material()

    w = BOOK_W_MM * MM
    h = BOOK_H_MM * MM
    gap = GAP_MM * MM
    row_pitch = ROW_PITCH_MM * MM

    ids = [ONLY_ID] if ONLY_ID else range(1, BOOK_COUNT + 1)
    made = 0
    sliced_ids = []
    used_mm = []
    row_cursor = {}   # 仮置き: 列ごとに「次の本を置くX位置」を覚えておく

    for bid in ids:
        index = bid - 1
        info = books.get(bid, {})
        series = info.get("series", "")
        japanese = series not in WESTERN_SERIES

        bk = None
        if ext_table and bid in ext_table:
            rec = ext_table[bid]
            cov, spn = rec[0], rec[1]
            if len(rec) > 2 and rec[2]:
                bk = rec[2]                      # uv_table の冊ごと back を最優先
        else:
            cov, spn = cover_rect(index), spine_rect(index)
        if bk is None:
            # books.json の series から社別マスを引く。引けなければ共有マス
            bk = back_rect_for(series) if series else shared_back_uv

        d_mm = thickness_mm(bid, series)
        used_mm.append(d_mm)
        d = d_mm * MM

        name = "book_%03d" % bid
        title = info.get("title", "")
        if APPEND_TITLE_TO_NAME and title:
            name = "%s_%s" % (name, safe_name(title))

        me, sliced = build_book_mesh(name, w, h, d, cov, spn, bk, edge_uv, japanese)
        if sliced:
            sliced_ids.append(bid)
        ob = bpy.data.objects.new(name, me)
        ob.data.materials.append(mat)
        coll.objects.link(ob)

        # 厚みがバラバラでも重ならないよう、置いたぶんだけ右へ詰めて並べる
        row = index // ROW_LENGTH
        x0 = row_cursor.get(row, 0.0)
        ob.location = (x0 + d * 0.5, row * row_pitch, 0.0)
        row_cursor[row] = x0 + d + gap

        ob["book_id"] = bid
        ob["thickness_mm"] = round(d_mm, 2)
        ob["spine_sliced"] = bool(sliced)
        if title:
            ob["title"] = title
        if series:
            ob["series"] = series
            ob["back_slot"] = BACK_SLOT_BY_SERIES.get(series, SLOT_BACK)
        ob["binding"] = "japanese" if japanese else "western"

        made += 1

    print("[books] 完了: %d冊 / コレクション '%s'" % (made, COLL_NAME))
    if used_mm:
        lo, hi = min(used_mm), max(used_mm)
        if hi - lo < 0.01:
            print("[books] 1冊 = %.1f × %.1f × %.1f mm" % (BOOK_W_MM, BOOK_H_MM, lo))
        else:
            print("[books] 1冊 = %.1f × %.1f mm / 厚み %.1f〜%.1f mm"
                  % (BOOK_W_MM, BOOK_H_MM, lo, hi))
    tri = made * 12 + len(sliced_ids) * 16   # 3枚貼りの冊は +16三角形
    print("[books] 三角形合計 = %d" % tri)
    if sliced_ids:
        print("[books] 背を3枚貼り(シャープ化)した冊: %d冊 → id %s"
              % (len(sliced_ids), " ".join(str(i) for i in sliced_ids)))
    if made > 1:
        print("[books] 検品のヒント: ONLY_ID = 1 にして1冊だけ作り、"
              "表紙の文字が鏡文字でないか・背が上下逆でないか・"
              "裏に出版社ロゴが出るかを先に確認")


if IN_BLENDER and __name__ == "__main__":
    main()