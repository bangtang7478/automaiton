"""python -m kenh_lua_dao.kiem_feed : kiểm từng nguồn cảnh báo còn chạy không."""
from kenh_chung import cau_hinh

from .nguon import FEED_CHET, kiem_feed

if __name__ == "__main__":
    cfg = cau_hinh.doc("kenh_lua_dao")
    for d in kiem_feed(cfg):
        print(f"{'OK ' if d['ok'] else 'CHET'} {d['ten']:10s} {d['so_tin_72h']:3d} tin/72h  {d['url']} {d['loi']}")
    for u, ghi in FEED_CHET:
        print(f"CHET {u}  ({ghi}, đã loại khỏi danh sách)")
