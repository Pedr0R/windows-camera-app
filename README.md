# Windows Camera Widget

Widget flutuante de câmera para Windows em Python (`Tkinter` + `OpenCV` + `Pillow`), sem bordas, com suporte a **4K / alto FPS**, **fixar no topo** (`Always on Top`) e controles que aparecem apenas ao passar o mouse.

## Recursos

- **Widget limpo e flutuante**: cantos arredondados nativos do Windows, sem barra de título; arraste em qualquer ponto para mover e pelo canto inferior direito para redimensionar.
- **Controles no hover**:
  - **Barra inferior translúcida**: seletor de câmera, menu de configurações (engrenagem), botão **Tirar Foto** e ícone de **Galeria** com contador de fotos salvas.
  - **Topo no hover**: indicador de resolução/FPS, botão **Fixar no topo** e **Fechar (`×`)**.
- **Alto desempenho e qualidade**: captura em thread dedicada com codec `MJPG`, padrão em **4K (3840x2160)** e fotos salvas em PNG sem perda em `Imagens\CameraApp`.

## Atalhos

- `Espaço` / `Enter`: tirar foto
- `Ctrl+T` ou duplo clique: fixar / desfixar no topo
- `Clique direito`: abrir menu de configurações
- `Esc`: fechar o widget

## Como executar

1. Instale o Python 3.10+.
2. Execute o `run.bat` (cria o `.venv`, instala as dependências e abre o widget).

## Como gerar o executável (`.exe`)

```powershell
.\.venv\Scripts\python.exe make_icon.py
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed --icon=camera.ico --name=CameraWidget camera_app.py
```

O executável será gerado em `dist\CameraWidget.exe`.
