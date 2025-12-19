# Vinted Price Updater

Aplicação desktop para automatizar a atualização de preços de itens na Vinted. Desenvolvida em Python com Interface Gráfica moderna (CustomTkinter) e automação robusta (Playwright).

## 🚀 Funcionalidades

- **Interface Gráfica**: Fácil de usar, sem necessidade de editar código.
- **Conexão por Navegador Aberto**: Conecta via CDP a uma aba já logada na Vinted.
- **Abrir Navegador em Debug**: Atalho para abrir Chrome/Edge/Brave com `--remote-debugging-port`.
- **Atualização em Lote**: Atualiza preços em faixa configurável (ex.: itens 1..10).
- **Configuração Flexível**: Defina o valor de redução e o intervalo de itens.
- **Logs em Tempo Real**: Acompanhe o progresso diretamente na aplicação.
- **Relatórios**: Gera arquivos JSON com o resultado das operações.

## 📋 Pré-requisitos

- Python 3.8 ou superior
- Windows (para o botão “Abrir Navegador (Debug)”)
- Chrome/Edge/Brave instalado

## 🔧 Instalação

1. **Clone o repositório** (ou extraia os arquivos):
   ```bash
   git clone https://github.com/seu-usuario/vinted-price-updater.git
   cd vinted-price-updater
   ```

2. **Crie um ambiente virtual** (Recomendado):
   ```bash
   python -m venv venv
   # Windows
   .\venv\Scripts\activate
   # Linux/Mac
   source venv/bin/activate
   ```

3. **Instale as dependências**:
   ```bash
   pip install -r requirements.txt
   ```

4. **(Opcional) Instale o Chromium do Playwright**:
   ```bash
   playwright install chromium
   ```

## ▶️ Como Usar

1. Execute o arquivo principal:
   ```bash
   python main.py
   ```

2. Na interface:
   - Clique em **🚀 Abrir Navegador (Debug)** (ou abra manualmente com `--remote-debugging-port=9222`).
   - Faça login na Vinted no navegador aberto.
   - Clique em **✅ Verificar** para checar Playwright e a porta CDP (opcional).
   - Clique em **🔍 Buscar** e selecione a aba da Vinted.
   - Ajuste o valor de **Redução** (padrão: €0.10).
   - Defina o **intervalo** de itens (ex.: `1` até `10`).
   - Clique em **▶ INICIAR ATUALIZAÇÃO**.

3. Acompanhe o progresso na janela de logs. O botão **PARAR** pode ser usado para interromper o processo entre itens.

## 📂 Estrutura do Projeto

```
vinted-price-updater/
├── main.py              # Ponto de entrada da aplicação
├── requirements.txt     # Dependências
├── .env.example         # Template de variáveis de ambiente
├── src/
│   ├── core/            # Lógica de negócio
│   │   ├── models.py    # Definição de dados
│   │   └── updater.py   # Automação Playwright
│   ├── ui/              # Interface Gráfica
│   │   └── app.py       # Janela principal
│   └── utils/           # Utilitários
│       └── logger.py    # Sistema de logs
```

## ⚠️ Aviso Legal

Esta ferramenta é para uso pessoal e educativo. O uso excessivo de automação pode violar os termos de serviço da Vinted. Use com moderação (respeitando os delays já implementados).

## 🛡️ Segurança

- O login ocorre diretamente no navegador aberto pelo usuário.
- Nenhuma informação é enviada para servidores externos.
