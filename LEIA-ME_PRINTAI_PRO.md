# Printaí Pro — Estúdio de Impressão Térmica & Etiquetas

**Hardware calibrado:** Mini Impressora Térmica **Oi Vida OI-1005** (`GEZHI micro-printer` / `mini-printer_201E`, 384 px = 48 mm úteis em bobina 58 mm)  
**Autoria:** *Made by Guilherme Pessoa • [@pesssgui](https://instagram.com/pesssgui)*

---

## Como Funciona a Conexão Automática (USB e Bluetooth)

### 1. Cabo USB (Plug & Play — Sem Precisar de Driver!)
- Quando você conecta a **Oi Vida OI-1005** no cabo USB, o Windows exibe em *Dispositivos* a mensagem genérica *"Nenhuma Impressora Conectada"* porque ela é um dispositivo bruto `GEZHI micro-printer` (`VID_28E9&PID_0289`).
- **Agora isso foi 100% resolvido internamente no Printaí Pro:** o programa conversa **direto com o chip USB da impressora (`usbprint.sys`)** sem depender de fila do Windows!
- Basta espetar o cabo USB com a impressora ligada: em até 2 segundos, o botão do topo muda sozinho para **`● Cabo USB • Oi Vida OI-1005 (GEZHI USB)`**!

### 2. Bluetooth Sem Fio (`mini-printer_201E`)
- O **Printaí Pro** detecta automaticamente sua **`mini-printer_201E`** pelo nome real do Bluetooth (`86:67:7A:10:20:1E`), ignorando portas fantasmas do Windows e fones/caixas de som, e conecta direto via protocolo **RFCOMM** com controle de fluxo de 512 bytes.
- *Dica:* Se ela estiver conectada ao celular via Bluetooth ao mesmo tempo, desligue o Bluetooth do celular para liberar a conexão com o notebook.

### 3. Wi-Fi / Rede (Porta 9100)
- A OI-1005 usa Bluetooth ou Cabo USB nativamente. Caso futuramente utilize uma impressora térmica de rede Wi-Fi, clique no botão de conexão no topo e marque **"Usar IP Wi-Fi (porta 9100)"**.

---

## Como Instalar / Abrir
- Use o atalho **`Printaí Pro`** já criado na sua **Área de Trabalho** ou **Menu Iniciar**;
- Ou clique com o **botão direito** em qualquer arquivo `.pdf`, `.docx`, `.png` ou `.jpg` e escolha **"Imprimir com Printaí Pro"**!
