# Windows camera widget

Aplicativo de câmera em Python para Windows que abre como um widget flutuante sem barra de título. A janela inicia no topo da tela em 560x350 pixels, fica fixada acima dos outros programas e oculta todos os botões enquanto o cursor está fora dela.

O vídeo usa DirectShow com codec MJPG e leitura em thread separada para evitar travamentos na interface. A resolução padrão tenta 3840x2160 pixels e cai para o máximo suportado pela câmera quando o hardware não aceita 4K.

## Controles

Passe o mouse sobre a janela para exibir a barra inferior translúcida e os botões do topo:

- O ícone de câmera à esquerda lista e alterna os dispositivos de vídeo detectados.
- O ícone de engrenagem abre o menu para fixar ou desfixar a janela, alternar o espelhamento, escolher a resolução, mudar o tamanho do widget ou fechar o aplicativo.
- O botão central "Tirar Foto" salva o quadro atual na resolução nativa da câmera em formato PNG na pasta `Pictures\CameraApp` do usuário.
- O ícone de galeria à direita mostra quantas fotos existem na pasta e abre o diretório no Explorador de Arquivos.
- Os botões no canto superior direito fixam a janela no topo ou fecham o widget.

Arraste qualquer ponto livre do vídeo para mover o widget pela tela. Arraste o canto inferior direito para redimensionar.

## Atalhos

- `Espaço` ou `Enter` tira uma foto.
- `Ctrl+T` ou duplo clique alterna a fixação no topo.
- O clique com o botão direito abre o menu de configurações.
- `Esc` fecha o aplicativo.

## Requisitos e execução

O projeto requer Python 3.10 ou superior no Windows. Execute o script `run.bat` para criar o ambiente virtual `.venv`, instalar `opencv-python` e `Pillow` quando ainda não estiverem presentes e abrir o widget sem janela de terminal.

## Gerar o executável

Para empacotar o aplicativo em um único arquivo `.exe` com o ícone de câmera:

```powershell
.\.venv\Scripts\python.exe make_icon.py
.\.venv\Scripts\pip.exe install pyinstaller
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean --onefile --windowed --icon=camera.ico --name=CameraWidget camera_app.py
```

O PyInstaller grava o executável final em `dist\CameraWidget.exe`.
