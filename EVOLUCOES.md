# Evoluções do Gerador de HTML com IA

## Novas Funcionalidades Implementadas

### 1. Múltiplos Index Bases (até 5)
- Permite adicionar até 5 arquivos HTML base diferentes
- Interface para gerenciar os index bases (adicionar, remover, renomear)
- Seleção do index base ativo para geração
- Validação de arquivos HTML

### 2. Upload de Logo da Empresa
- Campo para upload de imagens (PNG, JPG, SVG, etc.)
- Logo é convertido para base64 e incluído no HTML gerado
- Integração automática no cabeçalho da apresentação

### 3. Seleção de Paleta de Cores
- 5 paletas pré-definidas: Default (Verde), Azul, Roxo, Vermelho, Laranja
- Aplicação automática das cores em todo o HTML
- Preview visual das paletas na interface
- Substituição inteligente das cores no CSS

### 4. Menu de Especialidades
- **Suporte**: Especialista em atendimento ao cliente e suporte técnico
- **Comercial**: Especialista em vendas e desenvolvimento comercial
- **Financeiro**: Especialista em gestão financeira e controladoria
- **RH**: Especialista em recursos humanos e gestão de pessoas

### 5. Prompts Específicos por Especialidade

#### Suporte
- Foco em resolução de problemas técnicos
- Gestão de tickets e SLA
- Ferramentas de help desk
- Melhoria da experiência do cliente

#### Comercial
- Estratégias de vendas B2B e B2C
- Gestão de pipeline de vendas
- Técnicas de negociação
- Propostas comerciais impactantes

#### Financeiro
- Planejamento financeiro estratégico
- Análise de investimentos e ROI
- Controles internos e compliance
- Relatórios gerenciais

#### RH
- Recrutamento e seleção
- Desenvolvimento organizacional
- Gestão de performance
- Cultura organizacional

## Fluxo de Uso

1. **Configuração Inicial**:
   - Adicionar/gerenciar index bases
   - Fazer upload do logo (opcional)
   - Selecionar paleta de cores

2. **Seleção de Especialidade**:
   - Escolher entre Suporte, Comercial, Financeiro ou RH
   - O sistema aplica automaticamente o prompt específico

3. **Geração de Conteúdo**:
   - Inserir prompt específico para a área escolhida
   - Sistema gera HTML adaptado para a especialidade
   - Aplicação automática da paleta de cores
   - Inclusão do logo se fornecido

## Melhorias Técnicas

### Frontend (React + TypeScript)
- Interface responsiva e moderna
- Gerenciamento de estado para múltiplos index bases
- Upload de arquivos com validação
- Preview de paletas de cores
- Navegação entre configurações e especialidades

### Backend (FastAPI + Python)
- Suporte a upload de múltiplos arquivos
- Processamento de imagens para base64
- Sistema de prompts especializados
- Aplicação dinâmica de paletas de cores
- Pós-processamento inteligente do HTML

### Integração com IA
- Prompts contextualizados por especialidade
- Adaptação automática de conteúdo
- Remoção de elementos irrelevantes (ex: preços para áreas não comerciais)
- Aplicação de terminologia específica por área

## Como Usar

1. Inicie o backend: `uvicorn main:app --reload --host 0.0.0.0 --port 8000`
2. Inicie o frontend: `npm start`
3. Acesse http://localhost:3000
4. Configure seus index bases, logo e paleta
5. Escolha a especialidade desejada
6. Gere conteúdo específico para sua área

## Próximos Passos Sugeridos

- Adicionar mais especialidades (Marketing, TI, Jurídico, etc.)
- Implementar templates específicos por especialidade
- Sistema de salvamento de configurações
- Histórico de gerações por especialidade
- Integração com mais modelos de IA
- Export em diferentes formatos (PDF, PowerPoint, etc.)