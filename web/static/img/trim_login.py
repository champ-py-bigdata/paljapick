# trim_login.py
from PIL import Image, ImageChops

def trim_whitespace(input_path, output_path):
    img = Image.open(input_path).convert("RGBA")
    # 좌상단 픽셀을 배경으로 보고 잘라내기
    bg = Image.new("RGBA", img.size, img.getpixel((0, 0)))
    diff = ImageChops.difference(img, bg)
    bbox = diff.getbbox()
    if bbox:
        trimmed = img.crop(bbox)
        trimmed.save(output_path, format="PNG")
        print(f"Saved trimmed image: {output_path}")
    else:
        print("No bounding box found (image may be fully background).")

# ★ 로그인 버블만 트리밍
trim_whitespace(
    r"D:\kdh25py\project_team2_sbx\web\static\img\login_bubble.png",
    r"D:\kdh25py\project_team2_sbx\web\static\img\login_bubble_trim.png"
)