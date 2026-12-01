# Printaí Pro (v1.0.0)

**Sistema Open-Source para Mini Impressoras Térmicas 58 mm no Windows**  
*Open-source desktop thermal printing suite for 58 mm ESC/POS mini printers on Windows (USB Plug & Play, Bluetooth RFCOMM, and Wi-Fi).*

Criado e mantido por **Guilherme Pessoa** ([@pessgui](https://instagram.com/pessgui)).

---

## Principais Recursos / Key Features

- **Driver USB 64-bit Plug & Play embutido (`usbprint.sys`):** reconhece automaticamente mini impressoras térmicas 58 mm (como a **Oi Vida OI-1005 / GEZHI `VID_28E9&PID_0289`**) sem precisar instalar drivers externos + instalador de fila do Windows em 1 clique.
- **Bluetooth RFCOMM nativo + Wi-Fi TCP/IP (porta 9100):** Central de Conexões completa com testes sem gastar papel.
- **Etiquetas Adesivas Rápidas (1 clique + Enter):** grade adaptativa de até 30 produtos sem rolagem, logo personalizada, data de fabricação, validade em destaque e espaço em branco configurável para rasgar (padrão `7 mm`) + botão **Liberar papel**.
- **Estúdio Mini-Canva (Arquivos e Fotos):** imprime PDF (`PyMuPDF`), Word (`.docx`), PNG/JPG/WEBP, Drag & Drop e `Ctrl+V` com preset automático **Foto Fidedigna (Realista)**.
- **Modelos, Recibos, Ingressos Numerados (`{NUM}`), JSON com IA e Etiquetas ANVISA RDC 216/2004.**
- **Gerador de QR Code** e **Painel Administrativo** com histórico SQLite (WAL), exportação CSV, PIN de segurança e calibração técnica.

---

## Como Executar a partir do Código-Fonte / Build from Source

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Para gerar o executável Windows (`PrintaiPro.exe`) e o instalador (`PrintaiPro_Setup_v1.0.0.exe`):

```powershell
python installer\build_windows.py
iscc installer\PrintaiPro_Setup.iss
```

---

## Privacidade / Privacy Policy

O **Printaí Pro** executa **100% localmente** no computador do usuário. Nenhum dado de produtos, histórico de impressões, logomarcas, documentos ou telemetria é transmitido para servidores externos.

---

## Code Signing Policy

Free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- **Committers and reviewers:** Guilherme Pessoa ([@pessgui](https://instagram.com/pessgui))
- **Approvers:** Guilherme Pessoa
- **Build environment:** Automated builds via GitHub Actions (`.github/workflows/build-release.yml`) directly from this public repository.

---

## Licença / License

Distribuído sob a licença **MIT**. Veja o arquivo [LICENSE](LICENSE) para mais detalhes.  
Copyright © 2026 **Guilherme Pessoa (@pessgui)**.

