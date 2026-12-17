"""python -m kenh_tin_cong_nghe.kiem_feed : kiểm từng nguồn tin còn chạy không."""
from kenh_chung import cau_hinh

from .nguon import kiem_feed

if __name__ == "__main__":
    cfg = cau_hinh.doc("kenh_tin_cong_nghe")
    for d in kiem_feed(cfg):
        print(f"{'OK ' if d['ok'] else 'CHET'} {d['ten']:20s} {d['so_tin_24h']:3d} tin/24h  {d['url']} {d['loi']}")
