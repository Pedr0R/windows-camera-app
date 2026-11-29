from pathlib import Path
from PIL import Image, ImageDraw


def create_camera_icon(output_path: Path) -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Fundo quadrado arredondado moderno (estilo Windows 11 / macOS)
    pad = 24
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=110,
        fill=(24, 27, 36, 255),
        outline=(56, 62, 82, 255),
        width=8,
    )

    # Corpo da câmera
    body_box = [108, 176, 404, 376]
    draw.rounded_rectangle(body_box, radius=36, fill=(241, 245, 249, 255))

    # Topo / visor da câmera
    top_poly = [(184, 176), (206, 136), (306, 136), (328, 176)]
    draw.polygon(top_poly, fill=(241, 245, 249, 255))

    # Botão disparador superior esquerdo
    draw.rounded_rectangle([138, 154, 174, 176], radius=8, fill=(203, 213, 225, 255))

    # LED indicador azul/verde discreto no canto superior direito do corpo
    draw.ellipse([354, 204, 376, 226], fill=(59, 130, 246, 255))

    # Lente externa (anel escuro)
    cx, cy = 256, 278
    draw.ellipse([cx - 72, cy - 72, cx + 72, cy + 72], fill=(24, 27, 36, 255))
    # Lente intermediária (azul)
    draw.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], fill=(37, 99, 235, 255))
    # Lente interna (escura)
    draw.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=(15, 23, 42, 255))
    # Reflexo de vidro
    draw.ellipse([cx - 20, cy - 22, cx - 2, cy - 4], fill=(191, 219, 254, 220))
    draw.ellipse([cx + 10, cy + 10, cx + 18, cy + 18], fill=(147, 197, 253, 180))

    img.save(
        str(output_path),
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )


if __name__ == "__main__":
    out = Path(__file__).parent / "camera.ico"
    create_camera_icon(out)
    print(f"ICON_CREATED: {out}")
