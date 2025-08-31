# GERAI - Gerador de Apresentações HTML com IA

🚀 **Sistema inteligente para geração automática de apresentações HTML profissionais usando GPT-4o-mini**

## 📋 Descrição

O GERAI é uma aplicação web completa que permite gerar apresentações HTML profissionais e interativas usando inteligência artificial. O sistema utiliza o modelo GPT-4o-mini da OpenAI para criar conteúdo personalizado baseado em templates pré-definidos.

## 🚀 Funcionalidades

### 📊 **Análise Avançada de Dados**
- **Detecção Inteligente**: Reconhece automaticamente tipos de dados (monetário, temporal, categórico)
- **Estatísticas Completas**: Métricas avançadas, outliers, tendências e quartis
- **Insights Automáticos**: Análise financeira, performance e segmentação
- **Recomendações Estratégicas**: Sugestões baseadas nos padrões encontrados

### 🎨 **Dashboard Executivo**
- **Interface Moderna**: Design responsivo com tema claro/escuro
- **Gráficos Interativos**: Chart.js com 4 tipos de visualização
- **Estrutura Profissional**: 7-8 slides com narrativa visual
- **Métricas Visuais**: KPIs destacados e comparações temporais

### 📁 **Suporte a Múltiplos Formatos**
- **Excel (.xlsx)**: Processamento completo de todas as abas
- **CSV**: Análise estruturada de dados tabulares
- **PDF**: Extração de texto e dados

## 🛠️ Tecnologias

### Backend
- **Python 3.8+**
- **FastAPI**: API REST moderna e rápida
- **Pandas**: Manipulação e análise de dados
- **OpenPyXL**: Processamento de arquivos Excel
- **OpenAI GPT**: Geração de insights e análises

### Frontend
- **HTML5/CSS3**: Interface responsiva
- **Chart.js**: Gráficos interativos
- **JavaScript**: Funcionalidades dinâmicas

## 📦 Instalação

### Pré-requisitos
- Python 3.8 ou superior
- Chave da API OpenAI

### Configuração do Backend

```bash
# Clone o repositório
git clone https://github.com/Vcortez99-hub/gerador-html.git
cd gerador-html/backend

# Crie um ambiente virtual
python -m venv venv

# Ative o ambiente virtual
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Configure as variáveis de ambiente
# Copie o arquivo de exemplo
cp .env.example .env

# Edite o arquivo .env e adicione sua chave da API OpenAI
# OPENAI_API_KEY=sua_chave_da_api_openai_aqui

# Instale as dependências
pip install -r requirements.txt
```

## 🚀 Uso

### Iniciar o Servidor

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### Acessar a Aplicação

Abra seu navegador e acesse: `http://localhost:8000`

### Upload de Arquivos

1. **Selecione o arquivo** (Excel, CSV ou PDF)
2. **Clique em "Processar"**
3. **Aguarde a análise** (pode levar alguns minutos)
4. **Visualize o dashboard** gerado automaticamente

## 📊 Exemplos de Análises

### Métricas Financeiras
- Receita total identificada
- Ticket médio por segmento
- Análise de tendências
- Detecção de outliers

### Performance
- Métricas em crescimento/declínio
- Variabilidade de processos
- Segmentação de dados
- Recomendações estratégicas

## 📁 Estrutura do Projeto

```
gerador-html/
├── backend/
│   ├── main.py              # API principal
│   ├── index_base.html      # Template HTML
│   ├── requirements.txt     # Dependências Python
│   └── venv/               # Ambiente virtual
├── historico-html/         # Arquivos gerados
├── .gitignore             # Arquivos ignorados
└── README.md              # Documentação
```

## 🔧 Configuração Avançada

### Personalização de Prompts

O sistema utiliza prompts avançados para análise de dados. Você pode personalizar:

- **Métricas calculadas**: Modifique as estatísticas geradas
- **Insights automáticos**: Ajuste os padrões de detecção
- **Visualizações**: Customize os tipos de gráficos
- **Estrutura do dashboard**: Altere o layout dos slides

### Otimização de Performance

- **Processamento em lotes**: Para arquivos grandes (>1000 linhas)
- **Cache de resultados**: Evita reprocessamento desnecessário
- **Compressão de dados**: Reduz uso de tokens da API

## 🤝 Contribuição

1. Faça um fork do projeto
2. Crie uma branch para sua feature (`git checkout -b feature/AmazingFeature`)
3. Commit suas mudanças (`git commit -m 'Add some AmazingFeature'`)
4. Push para a branch (`git push origin feature/AmazingFeature`)
5. Abra um Pull Request

## 📝 Licença

Este projeto está sob a licença MIT. Veja o arquivo `LICENSE` para mais detalhes.

## 📞 Suporte

Para suporte e dúvidas:
- Abra uma issue no GitHub
- Entre em contato através do perfil do desenvolvedor

## 🔄 Atualizações Recentes

### v2.0 - Análise Avançada
- ✅ Detecção inteligente de tipos de dados
- ✅ Estatísticas avançadas com outliers e tendências
- ✅ Insights automáticos estratégicos
- ✅ Interface visual aprimorada
- ✅ Processamento otimizado para arquivos grandes

---

**Desenvolvido com ❤️ para transformar dados em insights acionáveis**