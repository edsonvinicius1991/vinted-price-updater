# Vinted Price Updater

Aplicação desktop para automatizar a atualização de preços de itens na Vinted. Desenvolvida em Python com Interface Gráfica moderna (CustomTkinter) e automação robusta (Playwright).

## 🚀 Funcionalidades

- **Interface Gráfica**: Fácil de usar, sem necessidade de editar código.
- **Login Automático**: Gerencia autenticação segura.
- **Persistência de Sessão**: Mantém o login ativo entre execuções (usa cookies criptografados).
- **Múltiplos Navegadores**: Suporte para Chrome, Edge, Firefox e navegadores customizados (como Comet).
- **Atualização em Lote**: Busca os itens mais recentes e atualiza os preços.
- **Configuração Flexível**: Defina o valor de redução e limite de itens.
- **Logs em Tempo Real**: Acompanhe o progresso diretamente na aplicação.
- **Modo Oculto**: Execute sem abrir o navegador (Headless).
- **Relatórios**: Gera arquivos JSON com o resultado das operações.

## 📋 Pré-requisitos

- Python 3.8 ou superior
- Google Chrome instalado (para o Playwright)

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

4. **Instale os navegadores do Playwright**:
   ```bash
   playwright install chromium
   ```

## ▶️ Como Usar

1. Execute o arquivo principal:
   ```bash
   python main.py
   ```

2. Na interface:
   - Digite seu **Email** e **Senha** da Vinted.
   - Ajuste o valor de **Redução** (padrão: €0.10).
   - Defina o **Limite** de itens a processar.
   - (Opcional) Marque "Modo Oculto" para não ver o navegador abrindo.
   - Clique em **INICIAR AUTOMAÇÃO**.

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

- Suas credenciais são usadas apenas localmente para login no navegador.
- Nenhuma informação é enviada para servidores externos.
