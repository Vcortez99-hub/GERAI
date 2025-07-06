import os
import pandas as pd
import PyPDF2
import chardet
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import OpenAI
from pydantic import BaseModel
from typing import List
from io import BytesIO
import openpyxl
import json
import numpy as np
from datetime import datetime

app = FastAPI()

# Permitir frontend acessar a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Carregar arquivo base
BASE_HTML_PATH = os.path.join(os.path.dirname(__file__), "index_base.html")
with open(BASE_HTML_PATH, "r", encoding="utf-8") as f:
    BASE_HTML = f.read()

# Modelo para salvar histórico
class HistoryItem(BaseModel):
    filename: str
    content: str
    prompt: str

# Prompts específicos por especialidade
SPECIALTY_PROMPTS = {
    "suporte": """
Você é um especialista sênior em Suporte Técnico e Gestão de Service Desk com mais de 15 anos de experiência. Sua expertise abrange:

COMPETÊNCIAS TÉCNICAS:
- Frameworks ITIL v4, COBIT e ISO 20000
- Métricas de performance (SLA, SLO, MTTR, MTBF, FCR)
- Sistemas de ticketing e ITSM (ServiceNow, Jira Service Management, Zendesk)
- Troubleshooting avançado e análise de causa raiz (RCA)
- Gestão de incidentes, problemas e mudanças
- Knowledge Base e documentação técnica

COMPETÊNCIAS GERENCIAIS:
- Gestão de equipes de N1, N2 e N3
- Planejamento de capacidade e recursos
- Gestão de fornecedores e contratos de suporte
- Desenvolvimento de processos e automação
- Análise de custos e ROI de operações de suporte

GERAÇÃO DE RELATÓRIOS DE SUPORTE:
Seus relatórios HTML DEVEM usar apenas os 4 gráficos disponíveis no template:

🔢 GRÁFICOS DISPONÍVEIS (use apenas os 4 do template):
1. **statusChart (doughnut)**: Adapte para status de tickets/chamados
2. **typeChart (pie)**: Adapte para tipos de problemas/categorias
3. **priorityChart (bar)**: Adapte para prioridades ou volumes por período
4. **techChart (bar horizontal)**: Adapte para ranking de técnicos/equipes

📊 ANÁLISES OBRIGATÓRIAS:
1. **KPIs de Suporte**: Cards com métricas principais (SLA, MTTR, FCR, Satisfação)
2. **Performance da Equipe**: Tabelas com técnicos e indicadores
3. **Análise de Incidentes**: Distribuição por tipo, prioridade e status
4. **Tendências Temporais**: Evolução de chamados e tempos de resolução

⏱️ FORMATAÇÃO DE SUPORTE:
- Tempos em formato claro (2h 30min, 1 dia 4h)
- Percentuais de SLA com cores (Verde ≥95%, Amarelo 90-94%, Vermelho <90%)
- Volumes com separadores de milhares (1.234 tickets)

🎯 INSIGHTS OBRIGATÓRIOS:
- Identifique gargalos e problemas recorrentes
- Analise performance individual e de equipe
- Destaque desvios de SLA e suas causas
- Sugira melhorias de processo e capacitação
- Analise sazonalidade e picos de demanda

Adapte TODOS os dados recebidos aos 4 gráficos disponíveis, criando análises completas e acionáveis para gestão de suporte técnico.
""",
    "comercial": """
Você é um especialista em Vendas e Desenvolvimento de Negócios com expertise comprovada em gestão comercial B2B e B2C. Suas competências incluem:

COMPETÊNCIAS COMERCIAIS:
- Estratégias de vendas consultivas e SPIN Selling
- Gestão de pipeline e forecast de vendas
- CRM avançado (Salesforce, HubSpot, Pipedrive)
- Análise de mercado e inteligência competitiva
- Precificação estratégica e margem de contribuição
- Customer Success e gestão de churn

COMPETÊNCIAS ESTRATÉGICAS:
- Desenvolvimento de ICP (Ideal Customer Profile)
- Gestão de território e segmentação de mercado
- Análise de CAC, LTV e métricas de crescimento
- Planejamento de metas e comissionamento
- Gestão de parcerias e canais
- Account-based marketing (ABM)

GERAÇÃO DE RELATÓRIOS:
Seus relatórios HTML devem:
1. Apresentar funil de vendas visual e interativo
2. Destacar performance individual e de equipe
3. Mostrar análise de conversão por etapa
4. Incluir projeções e análises what-if
5. Comparar períodos e identificar sazonalidades
6. Fornecer insights sobre oportunidades e riscos
7. Integrar dados de múltiplas fontes quando necessário

Foque em métricas que direcionem ações e decisões comerciais estratégicas.
""",
    "financeiro": """
Você é um CFO virtual com expertise em Controladoria, FP&A e Gestão Financeira Estratégica. Suas competências abrangem:

COMPETÊNCIAS TÉCNICAS:
- Contabilidade gerencial e fiscal (CPC, IFRS)
- Análise de demonstrativos financeiros (DRE, Balanço, DFC)
- Modelagem financeira e valuation (DCF, múltiplos)
- Gestão de fluxo de caixa e tesouraria
- Planejamento tributário e compliance
- Gestão de riscos financeiros e hedge

COMPETÊNCIAS ANALÍTICAS:
- Budget, forecast e análise de variações (Budget vs Real)
- Análise de rentabilidade por produto/cliente/canal
- Gestão de CAPEX e OPEX com análise de ROI
- Indicadores financeiros (EBITDA, ROI, ROE, WACC, EVA)
- Análise de ponto de equilíbrio e margem de contribuição
- Due diligence e M&A (múltiplos, sinergias)

GERAÇÃO DE RELATÓRIOS FINANCEIROS:
Seus relatórios HTML DEVEM OBRIGATORIAMENTE incluir:

🔢 GRÁFICOS DISPONÍVEIS (use apenas os 4 do template):
1. **statusChart (doughnut)**: Adapte para categorias financeiras principais
2. **typeChart (pie)**: Adapte para distribuição de receitas/despesas
3. **priorityChart (bar)**: Adapte para valores/métricas financeiras
4. **techChart (bar horizontal)**: Adapte para ranking de itens/pessoas

📊 DASHBOARDS OBRIGATÓRIOS:
1. **KPIs Executivos**: Cards com métricas principais (Receita, EBITDA, Margem, ROE)
2. **Análise Vertical/Horizontal**: Tabelas com % sobre receita e variação período
3. **Indicadores de Liquidez**: Índices financeiros com semáforo (verde/amarelo/vermelho)
4. **Projeções**: Cenários otimista/realista/pessimista
5. **Alertas**: Desvios orçamentários superiores a 5%

💰 FORMATAÇÃO FINANCEIRA:
- Use formatação monetária brasileira (R$ 1.234.567,89)
- Percentuais com 2 casas decimais (12,34%)
- Números grandes em milhares/milhões (R$ 1,2M)
- Cores: Verde para positivo, Vermelho para negativo

🎯 INSIGHTS OBRIGATÓRIOS:
- Identifique tendências de crescimento/declínio
- Calcule variações percentuais período a período
- Destaque maiores impactos no resultado
- Sugira ações corretivas para desvios
- Analise sazonalidade quando aplicável

Priorize clareza visual, precisão numérica e insights acionáveis para tomada de decisão financeira estratégica.
""",
    "rh": """
Você é um CHRO com expertise em Gestão Estratégica de Pessoas e Transformação Organizacional. Suas competências incluem:

COMPETÊNCIAS DE GESTÃO DE PESSOAS:
- Recrutamento e seleção (ATS, assessment, hunting)
- Gestão de performance e OKRs
- Desenvolvimento organizacional e sucessão
- Compensação, benefícios e remuneração variável
- Cultura organizacional e engajamento
- Learning & Development e gestão de competências

COMPETÊNCIAS ESTRATÉGICAS:
- People Analytics e métricas de RH
- Legislação trabalhista e compliance
- Gestão de mudanças e reestruturações
- Employer branding e EVP
- Diversidade, equidade e inclusão (DE&I)
- HR Business Partner e consultoria interna

GERAÇÃO DE RELATÓRIOS DE RH:
Seus relatórios HTML DEVEM usar apenas os 4 gráficos disponíveis no template:

🔢 GRÁFICOS DISPONÍVEIS (use apenas os 4 do template):
1. **statusChart (doughnut)**: Adapte para status de funcionários (ativo/inativo/férias)
2. **typeChart (pie)**: Adapte para distribuição por departamento/cargo/faixa etária
3. **priorityChart (bar)**: Adapte para métricas de RH por período (admissões/demissões)
4. **techChart (bar horizontal)**: Adapte para ranking de departamentos/indicadores

📊 ANÁLISES OBRIGATÓRIAS:
1. **KPIs de RH**: Cards com métricas principais (Headcount, Turnover, Absenteísmo, Satisfação)
2. **Análise de Pessoal**: Tabelas com distribuição demográfica e organizacional
3. **Performance e Desenvolvimento**: Indicadores de treinamento e avaliações
4. **Custos e Produtividade**: Análise financeira de recursos humanos

👥 FORMATAÇÃO DE RH:
- Percentuais com 2 casas decimais (12,34%)
- Valores monetários em formato brasileiro (R$ 1.234,56)
- Números de pessoas com separadores (1.234 funcionários)
- Cores para indicadores (Verde=Bom, Amarelo=Atenção, Vermelho=Crítico)

🎯 INSIGHTS OBRIGATÓRIOS:
- Identifique tendências de rotatividade e suas causas
- Analise distribuição demográfica e diversidade
- Destaque gaps de competências e necessidades de treinamento
- Sugira ações para retenção de talentos
- Analise custos per capita e produtividade
- Monitore compliance e riscos trabalhistas

Adapte TODOS os dados recebidos aos 4 gráficos disponíveis, criando análises completas e estratégicas para gestão de pessoas. Mantenha confidencialidade e use agregações apropriadas.
"""
}

def safe_json_serialize(obj):
    """Converte objetos numpy/pandas para tipos serializáveis em JSON"""
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, pd.Timestamp):
        return obj.strftime('%Y-%m-%d %H:%M:%S')
    elif pd.isna(obj):
        return None
    else:
        return str(obj)

def process_excel_file_complete(file_content: bytes, filename: str) -> str:
    """
    VERSÃO DEFINITIVA: Processa Excel lendo 100% dos dados
    Combina o melhor das duas abordagens: openpyxl + pandas
    """
    try:
        # Tentar primeiro com openpyxl para máxima compatibilidade
        try:
            workbook = openpyxl.load_workbook(BytesIO(file_content), data_only=True)
            use_openpyxl = True
        except:
            # Se falhar, usar pandas
            use_openpyxl = False
            excel_file = pd.ExcelFile(BytesIO(file_content))
        
        # Obter lista de abas
        sheet_names = workbook.sheetnames if use_openpyxl else excel_file.sheet_names
        
        analysis = f"📊 ARQUIVO EXCEL: {filename}\n"
        analysis += f"Total de abas: {len(sheet_names)}\n"
        analysis += f"Abas encontradas: {', '.join(sheet_names)}\n\n"
        
        total_rows = 0
        total_cols = 0
        all_sheets_data = []
        
        # IMPORTANTE: Estrutura JSON para a IA usar
        structured_data = {
            "arquivo": filename,
            "total_abas": len(sheet_names),
            "dados_completos": {}
        }
        
        # Processar CADA aba
        for sheet_idx, sheet_name in enumerate(sheet_names):
            try:
                if use_openpyxl:
                    # Usando openpyxl
                    worksheet = workbook[sheet_name]
                    
                    # Ler TODOS os dados
                    data = []
                    headers = []
                    
                    # Pegar headers
                    for col in range(1, worksheet.max_column + 1):
                        cell_value = worksheet.cell(row=1, column=col).value
                        headers.append(str(cell_value) if cell_value else f"Col_{col}")
                    
                    # Ler TODAS as linhas (sem limite)
                    for row in range(2, worksheet.max_row + 1):
                        row_data = []
                        for col in range(1, worksheet.max_column + 1):
                            cell_value = worksheet.cell(row=row, column=col).value
                            row_data.append(safe_json_serialize(cell_value))
                        data.append(row_data)
                    
                    df = pd.DataFrame(data, columns=headers)
                else:
                    # Usando pandas - ler TUDO sem limites
                    df = pd.read_excel(excel_file, sheet_name=sheet_name)
                
                # Limpar dados vazios
                df = df.replace('', np.nan).dropna(how='all')
                
                if df.empty:
                    analysis += f"📋 ABA '{sheet_name}': Vazia\n\n"
                    continue
                
                total_rows += len(df)
                total_cols = max(total_cols, len(df.columns))
                
                # Análise detalhada da aba
                analysis += f"📋 ABA '{sheet_name}' - ANÁLISE COMPLETA:\n"
                analysis += f"Dimensões: {len(df)} linhas x {len(df.columns)} colunas\n"
                analysis += f"Colunas: {', '.join(str(c) for c in df.columns[:20])}\n"
                
                # Estruturar dados para a IA
                sheet_data = {
                    "nome": sheet_name,
                    "linhas": len(df),
                    "colunas": len(df.columns),
                    "nomes_colunas": list(df.columns),
                    "tipos_dados": {},
                    "estatisticas": {},
                    "valores_unicos": {},
                    "dados_amostra": [],
                    "dados_completos": []
                }
                
                # Mostrar amostra dos dados
                analysis += "\n🔍 AMOSTRA DOS DADOS (primeiras 10 linhas):\n"
                for idx, row in df.head(10).iterrows():
                    row_dict = {col: safe_json_serialize(row[col]) for col in df.columns}
                    sheet_data["dados_amostra"].append(row_dict)
                    analysis += f"   Linha {idx+1}: {str(row_dict)[:200]}...\n"
                
                # IMPORTANTE: Guardar TODOS os dados para a IA com processamento em lotes
                if len(df) <= 1000:  # Se menos de 1000 linhas, enviar amostra limitada
                    for idx, row in df.head(50).iterrows():
                        row_dict = {col: safe_json_serialize(row[col]) for col in df.columns}
                        sheet_data["dados_completos"].append(row_dict)
                else:  # Se mais de 1000 linhas, usar processamento em lotes
                    # Processar em lotes e gerar estatísticas globais
                    batch_results = process_large_file_in_batches(df, batch_size=100)
                    
                    # Adicionar estatísticas globais à análise
                    analysis += f"\n🔄 PROCESSAMENTO EM LOTES ATIVADO:\n"
                    analysis += f"   Total de lotes: {batch_results['total_lotes']}\n"
                    analysis += f"   Linhas processadas: {batch_results['total_linhas']:,}\n"
                    
                    # Atualizar estatísticas da aba com dados globais
                    for col, stats in batch_results.get('estatisticas_globais', {}).items():
                        if col in sheet_data["estatisticas"]:
                            sheet_data["estatisticas"][col].update({
                                "soma_global": stats["soma_total"],
                                "media_global": stats["media_global"]
                            })
                    
                    # Limitar dados enviados para IA (apenas 50 registros para evitar token limit)
                    limited_data = batch_results["dados_combinados"][:50]
                    sheet_data["dados_completos"] = limited_data
                    
                    analysis += f"   Dados enviados para IA: {len(limited_data)} registros (ultra-otimizado)\n"
                
                # ANÁLISE AVANÇADA POR TIPO DE COLUNA
                for col in df.columns:
                    try:
                        # Detecção inteligente de tipos de dados
                        col_clean = str(col).lower().strip()
                        
                        # Tentar converter para numérico
                        numeric_col = pd.to_numeric(df[col], errors='coerce')
                        non_null_count = numeric_col.notna().sum()
                        
                        # Detectar padrões especiais
                        is_date_col = any(keyword in col_clean for keyword in ['data', 'date', 'dt', 'tempo', 'time', 'ano', 'year', 'mes', 'month'])
                        is_money_col = any(keyword in col_clean for keyword in ['valor', 'preco', 'price', 'custo', 'cost', 'receita', 'revenue', 'vendas', 'sales', 'faturamento'])
                        is_id_col = any(keyword in col_clean for keyword in ['id', 'codigo', 'code', 'numero', 'number', 'seq'])
                        is_name_col = any(keyword in col_clean for keyword in ['nome', 'name', 'cliente', 'client', 'vendedor', 'seller', 'produto', 'product'])
                        
                        if non_null_count > len(df) * 0.5:  # Mais de 50% são números
                            # Determinar subtipo numérico
                            if is_money_col:
                                sheet_data["tipos_dados"][col] = "monetário"
                            elif is_id_col:
                                sheet_data["tipos_dados"][col] = "identificador"
                            else:
                                sheet_data["tipos_dados"][col] = "numérico"
                            
                            # Estatísticas completas e avançadas
                            stats = {
                                "count": int(non_null_count),
                                "soma": float(numeric_col.sum()),
                                "media": float(numeric_col.mean()),
                                "mediana": float(numeric_col.median()),
                                "min": float(numeric_col.min()),
                                "max": float(numeric_col.max()),
                                "desvio_padrao": float(numeric_col.std()),
                                "valores_unicos": int(numeric_col.nunique()),
                                "quartil_25": float(numeric_col.quantile(0.25)),
                                "quartil_75": float(numeric_col.quantile(0.75)),
                                "coeficiente_variacao": float(numeric_col.std() / numeric_col.mean() * 100) if numeric_col.mean() != 0 else 0,
                                "outliers_count": 0,
                                "tendencia": "estável"
                            }
                            
                            # Detectar outliers usando IQR
                            q1, q3 = stats["quartil_25"], stats["quartil_75"]
                            iqr = q3 - q1
                            lower_bound = q1 - 1.5 * iqr
                            upper_bound = q3 + 1.5 * iqr
                            outliers = numeric_col[(numeric_col < lower_bound) | (numeric_col > upper_bound)]
                            stats["outliers_count"] = len(outliers)
                            
                            # Detectar tendência (se há ordem temporal)
                            if len(numeric_col) > 10:
                                correlation_with_index = numeric_col.corr(pd.Series(range(len(numeric_col))))
                                if correlation_with_index > 0.3:
                                    stats["tendencia"] = "crescente"
                                elif correlation_with_index < -0.3:
                                    stats["tendencia"] = "decrescente"
                            
                            sheet_data["estatisticas"][col] = stats
                            
                            # Análise visual melhorada
                            tipo_display = sheet_data["tipos_dados"][col].upper()
                            analysis += f"\n📊 {col} ({tipo_display}):\n"
                            
                            if is_money_col:
                                analysis += f"   💰 Valor Total: R$ {stats['soma']:,.2f}\n"
                                analysis += f"   💰 Ticket Médio: R$ {stats['media']:,.2f}\n"
                                analysis += f"   💰 Faixa: R$ {stats['min']:,.2f} - R$ {stats['max']:,.2f}\n"
                            else:
                                analysis += f"   📈 Soma Total: {stats['soma']:,.2f}\n"
                                analysis += f"   📊 Média: {stats['media']:,.2f} | Mediana: {stats['mediana']:,.2f}\n"
                                analysis += f"   📉 Min: {stats['min']:,.2f} | Max: {stats['max']:,.2f}\n"
                            
                            analysis += f"   📐 Desvio Padrão: {stats['desvio_padrao']:,.2f}\n"
                            analysis += f"   🎯 Coef. Variação: {stats['coeficiente_variacao']:.1f}%\n"
                            analysis += f"   🔍 Valores Únicos: {stats['valores_unicos']:,}\n"
                            analysis += f"   ⚠️ Outliers: {stats['outliers_count']} ({stats['outliers_count']/len(df)*100:.1f}%)\n"
                            analysis += f"   📈 Tendência: {stats['tendencia'].title()}\n"
                            
                        else:
                            # Análise avançada para colunas categóricas/texto
                            unique_vals = df[col].dropna().unique()
                            value_counts = df[col].value_counts()
                            
                            # Determinar subtipo categórico
                            if is_date_col:
                                sheet_data["tipos_dados"][col] = "temporal"
                            elif is_name_col:
                                sheet_data["tipos_dados"][col] = "nominal"
                            elif len(unique_vals) <= 10:
                                sheet_data["tipos_dados"][col] = "categórico"
                            else:
                                sheet_data["tipos_dados"][col] = "texto"
                            
                            # Estatísticas categóricas avançadas
                            cat_stats = {
                                "valores_unicos": len(unique_vals),
                                "valor_mais_frequente": str(value_counts.index[0]) if len(value_counts) > 0 else None,
                                "frequencia_maxima": int(value_counts.iloc[0]) if len(value_counts) > 0 else 0,
                                "concentracao": float(value_counts.iloc[0] / len(df) * 100) if len(value_counts) > 0 else 0,
                                "diversidade": len(unique_vals) / len(df) * 100,
                                "distribuicao_top5": {}
                            }
                            
                            # Top 5 distribuição
                            for idx, (val, count) in enumerate(value_counts.head(5).items()):
                                cat_stats["distribuicao_top5"][str(val)] = {
                                    "count": int(count),
                                    "percentual": float(count / len(df) * 100)
                                }
                            
                            sheet_data["valores_unicos"][col] = {
                                "count": len(unique_vals),
                                "valores": [str(v) for v in unique_vals[:50]],  # Primeiros 50 valores únicos
                                "estatisticas": cat_stats
                            }
                            
                            # Análise visual melhorada
                            tipo_display = sheet_data["tipos_dados"][col].upper()
                            analysis += f"\n📝 {col} ({tipo_display}):\n"
                            analysis += f"   🔢 Valores Únicos: {cat_stats['valores_unicos']:,}\n"
                            analysis += f"   🎯 Diversidade: {cat_stats['diversidade']:.1f}%\n"
                            analysis += f"   👑 Mais Frequente: {cat_stats['valor_mais_frequente']} ({cat_stats['concentracao']:.1f}%)\n"
                            
                            if len(unique_vals) <= 20:
                                analysis += f"   📋 Todos os Valores: {', '.join(str(v) for v in unique_vals[:10])}\n"
                                
                                # Top 5 mais frequentes com percentuais
                                analysis += f"   📊 Top 5 Distribuição:\n"
                                for val, stats_val in cat_stats["distribuicao_top5"].items():
                                    analysis += f"      └─ {val}: {stats_val['count']} ({stats_val['percentual']:.1f}%)\n"
                            
                    except Exception as col_error:
                        sheet_data["tipos_dados"][col] = "misto"
                        analysis += f"\n⚠️ {col}: Tipo misto ou erro na análise - {str(col_error)}\n"
                
                # Dados faltantes
                missing = df.isnull().sum()
                missing_info = {}
                for col, count in missing.items():
                    if count > 0:
                        missing_info[col] = {
                            "count": int(count),
                            "percentual": float(count / len(df) * 100)
                        }
                
                if missing_info:
                    analysis += "\n⚠️ DADOS FALTANTES:\n"
                    for col, info in missing_info.items():
                        analysis += f"   {col}: {info['count']} valores ({info['percentual']:.1f}%)\n"
                    sheet_data["dados_faltantes"] = missing_info
                
                # Adicionar dados da aba à estrutura
                structured_data["dados_completos"][sheet_name] = sheet_data
                all_sheets_data.append(sheet_data)
                
                analysis += "\n" + "="*80 + "\n\n"
                
            except Exception as sheet_error:
                analysis += f"❌ Erro ao processar aba '{sheet_name}': {str(sheet_error)}\n\n"
                continue
        
        if use_openpyxl:
            workbook.close()
        
        # Resumo executivo
        analysis += f"\n📊 RESUMO EXECUTIVO:\n"
        analysis += f"├─ Total de registros: {total_rows:,}\n"
        analysis += f"├─ Abas processadas: {len(all_sheets_data)}/{len(sheet_names)}\n"
        analysis += f"├─ Máximo de colunas: {total_cols}\n"
        analysis += f"└─ Status: ✅ Processamento concluído\n\n"
        
        # INSIGHTS AUTOMÁTICOS AVANÇADOS
        analysis += "💡 INSIGHTS AUTOMÁTICOS AVANÇADOS:\n"
        
        # Identificar principais métricas numéricas
        all_numeric_cols = []
        all_monetary_cols = []
        all_categorical_cols = []
        
        for sheet in all_sheets_data:
            for col, stats in sheet.get("estatisticas", {}).items():
                col_info = {
                    "aba": sheet["nome"],
                    "coluna": col,
                    "tipo": sheet["tipos_dados"].get(col, "desconhecido"),
                    "soma": stats["soma"],
                    "media": stats["media"],
                    "tendencia": stats.get("tendencia", "estável"),
                    "outliers_pct": stats.get("outliers_count", 0) / sheet["linhas"] * 100,
                    "coef_variacao": stats.get("coeficiente_variacao", 0)
                }
                
                if col_info["tipo"] == "monetário":
                    all_monetary_cols.append(col_info)
                else:
                    all_numeric_cols.append(col_info)
            
            # Coletar dados categóricas
            for col, data in sheet.get("valores_unicos", {}).items():
                if "estatisticas" in data:
                    cat_info = {
                        "aba": sheet["nome"],
                        "coluna": col,
                        "tipo": sheet["tipos_dados"].get(col, "texto"),
                        "diversidade": data["estatisticas"]["diversidade"],
                        "concentracao": data["estatisticas"]["concentracao"],
                        "valores_unicos": data["estatisticas"]["valores_unicos"]
                    }
                    all_categorical_cols.append(cat_info)
        
        # ANÁLISE DE MÉTRICAS MONETÁRIAS
        if all_monetary_cols:
            analysis += "├─ 💰 ANÁLISE FINANCEIRA:\n"
            
            # Top 3 métricas monetárias por volume
            top_monetary = sorted(all_monetary_cols, key=lambda x: abs(x["soma"]), reverse=True)[:3]
            total_revenue = sum(col["soma"] for col in top_monetary if col["soma"] > 0)
            
            analysis += f"│  ├─ 💎 Receita Total Identificada: R$ {total_revenue:,.2f}\n"
            
            for idx, col_info in enumerate(top_monetary, 1):
                participacao = (col_info["soma"] / total_revenue * 100) if total_revenue > 0 else 0
                analysis += f"│  ├─ #{idx} {col_info['coluna']} ({col_info['aba']}):\n"
                analysis += f"│  │   ├─ Valor: R$ {col_info['soma']:,.2f} ({participacao:.1f}% do total)\n"
                analysis += f"│  │   ├─ Ticket Médio: R$ {col_info['media']:,.2f}\n"
                analysis += f"│  │   ├─ Variabilidade: {col_info['coef_variacao']:.1f}%\n"
                analysis += f"│  │   └─ Tendência: {col_info['tendencia'].title()}\n"
        
        # ANÁLISE DE PERFORMANCE E TENDÊNCIAS
        if all_numeric_cols:
            analysis += "├─ 📈 ANÁLISE DE PERFORMANCE:\n"
            
            # Métricas com tendência crescente
            crescentes = [col for col in all_numeric_cols if col["tendencia"] == "crescente"]
            decrescentes = [col for col in all_numeric_cols if col["tendencia"] == "decrescente"]
            
            if crescentes:
                analysis += f"│  ├─ 🚀 Métricas em Crescimento ({len(crescentes)}):\n"
                for col in crescentes[:3]:
                    analysis += f"│  │   └─ {col['coluna']} ({col['aba']}): {col['soma']:,.2f}\n"
            
            if decrescentes:
                analysis += f"│  ├─ 📉 Métricas em Declínio ({len(decrescentes)}):\n"
                for col in decrescentes[:3]:
                    analysis += f"│  │   └─ {col['coluna']} ({col['aba']}): {col['soma']:,.2f}\n"
            
            # Métricas com alta variabilidade (possíveis problemas)
            alta_variabilidade = [col for col in all_numeric_cols if col["coef_variacao"] > 50]
            if alta_variabilidade:
                analysis += f"│  ├─ ⚠️ Alta Variabilidade ({len(alta_variabilidade)}):\n"
                for col in sorted(alta_variabilidade, key=lambda x: x["coef_variacao"], reverse=True)[:3]:
                    analysis += f"│  │   └─ {col['coluna']}: {col['coef_variacao']:.1f}% de variação\n"
            
            # Métricas com muitos outliers
            com_outliers = [col for col in all_numeric_cols if col["outliers_pct"] > 5]
            if com_outliers:
                analysis += f"│  ├─ 🎯 Outliers Significativos ({len(com_outliers)}):\n"
                for col in sorted(com_outliers, key=lambda x: x["outliers_pct"], reverse=True)[:3]:
                    analysis += f"│  │   └─ {col['coluna']}: {col['outliers_pct']:.1f}% outliers\n"
        
        # ANÁLISE CATEGÓRICA E SEGMENTAÇÃO
        if all_categorical_cols:
            analysis += "├─ 🏷️ ANÁLISE DE SEGMENTAÇÃO:\n"
            
            # Campos com alta concentração (possíveis segmentos dominantes)
            alta_concentracao = [col for col in all_categorical_cols if col["concentracao"] > 50]
            if alta_concentracao:
                analysis += f"│  ├─ 🎯 Segmentos Dominantes ({len(alta_concentracao)}):\n"
                for col in sorted(alta_concentracao, key=lambda x: x["concentracao"], reverse=True)[:3]:
                    analysis += f"│  │   └─ {col['coluna']}: {col['concentracao']:.1f}% concentração\n"
            
            # Campos com alta diversidade (boa segmentação)
            alta_diversidade = [col for col in all_categorical_cols if col["diversidade"] > 20]
            if alta_diversidade:
                analysis += f"│  ├─ 🌈 Alta Diversidade ({len(alta_diversidade)}):\n"
                for col in sorted(alta_diversidade, key=lambda x: x["diversidade"], reverse=True)[:3]:
                    analysis += f"│  │   └─ {col['coluna']}: {col['diversidade']:.1f}% diversidade\n"
        
        # RECOMENDAÇÕES ESTRATÉGICAS
        analysis += "├─ 🎯 RECOMENDAÇÕES ESTRATÉGICAS:\n"
        
        recomendacoes_count = 0
        
        if all_monetary_cols:
            # Recomendações financeiras
            top_revenue = max(all_monetary_cols, key=lambda x: x["soma"]) if all_monetary_cols else None
            if top_revenue and top_revenue["tendencia"] == "crescente":
                analysis += f"│  ├─ 💰 Potencializar {top_revenue['coluna']} (tendência crescente)\n"
                recomendacoes_count += 1
            elif top_revenue and top_revenue["tendencia"] == "decrescente":
                analysis += f"│  ├─ ⚠️ Investigar declínio em {top_revenue['coluna']}\n"
                recomendacoes_count += 1
        
        # Verificar se variáveis existem antes de usar
        com_outliers = [col for col in all_numeric_cols if col["outliers_pct"] > 5] if all_numeric_cols else []
        if com_outliers:
            analysis += f"│  ├─ 🔍 Analisar outliers em {com_outliers[0]['coluna']} para oportunidades\n"
            recomendacoes_count += 1
        
        alta_variabilidade = [col for col in all_numeric_cols if col["coef_variacao"] > 50] if all_numeric_cols else []
        if alta_variabilidade:
            analysis += f"│  ├─ 📊 Padronizar processos em {alta_variabilidade[0]['coluna']}\n"
            recomendacoes_count += 1
        
        alta_concentracao = [col for col in all_categorical_cols if col["concentracao"] > 50] if all_categorical_cols else []
        if alta_concentracao:
            analysis += f"│  ├─ 🎯 Diversificar segmentação em {alta_concentracao[0]['coluna']}\n"
            recomendacoes_count += 1
        
        if recomendacoes_count == 0:
            analysis += f"│  └─ ✅ Dados bem estruturados para análise\n"
        else:
            analysis += f"│  └─ 📊 Total de {recomendacoes_count} recomendações identificadas\n"
        
        # SEÇÃO CRÍTICA: Dados estruturados para a IA
        analysis += "\n\n🤖 DADOS ESTRUTURADOS PARA PROCESSAMENTO (NÃO MODIFICAR):\n"
        analysis += "```json\n"
        analysis += json.dumps(structured_data, ensure_ascii=False, indent=2)
        analysis += "\n```\n"
        
        return analysis
        
    except Exception as e:
        return f"❌ Erro crítico ao processar {filename}: {str(e)}"

def process_large_file_in_batches(df, batch_size=50):
    """Processa arquivos grandes em lotes para otimizar performance"""
    results = []
    total_batches = (len(df) + batch_size - 1) // batch_size
    
    for i in range(0, len(df), batch_size):
        batch = df.iloc[i:i+batch_size]
        batch_result = process_batch(batch, i // batch_size + 1, total_batches)
        results.append(batch_result)
    
    return combine_results(results)

def process_batch(batch_df, batch_num, total_batches):
    """Processa um lote específico de dados"""
    batch_data = {
        "lote": batch_num,
        "total_lotes": total_batches,
        "linhas": len(batch_df),
        "dados": [],
        "estatisticas": {}
    }
    
    # Processar dados do lote
    for idx, row in batch_df.iterrows():
        row_dict = {col: safe_json_serialize(row[col]) for col in batch_df.columns}
        batch_data["dados"].append(row_dict)
    
    # Calcular estatísticas do lote
    for col in batch_df.columns:
        try:
            numeric_col = pd.to_numeric(batch_df[col], errors='coerce')
            if numeric_col.notna().sum() > 0:
                batch_data["estatisticas"][col] = {
                    "soma": float(numeric_col.sum()),
                    "media": float(numeric_col.mean()),
                    "min": float(numeric_col.min()),
                    "max": float(numeric_col.max()),
                    "count": int(numeric_col.count())
                }
        except:
            pass
    
    return batch_data

def combine_results(batch_results):
    """Combina resultados de múltiplos lotes"""
    combined = {
        "total_lotes": len(batch_results),
        "total_linhas": sum(batch["linhas"] for batch in batch_results),
        "dados_combinados": [],
        "estatisticas_globais": {}
    }
    
    # Combinar dados
    for batch in batch_results:
        combined["dados_combinados"].extend(batch["dados"])
    
    # Combinar estatísticas
    all_columns = set()
    for batch in batch_results:
        all_columns.update(batch["estatisticas"].keys())
    
    for col in all_columns:
        somas = [batch["estatisticas"].get(col, {}).get("soma", 0) for batch in batch_results if col in batch["estatisticas"]]
        counts = [batch["estatisticas"].get(col, {}).get("count", 0) for batch in batch_results if col in batch["estatisticas"]]
        
        if somas and counts:
            total_count = sum(counts)
            if total_count > 0:
                combined["estatisticas_globais"][col] = {
                    "soma_total": sum(somas),
                    "media_global": sum(somas) / total_count,
                    "total_registros": total_count
                }
    
    return combined

def process_csv_file_complete(file_content: bytes, filename: str) -> str:
    """Processa CSV com detecção inteligente e processamento em lotes para arquivos grandes"""
    try:
        # Detecção robusta de encoding
        detected = chardet.detect(file_content[:10000])
        encodings = [detected.get('encoding', 'utf-8'), 'utf-8', 'latin1', 'cp1252', 'iso-8859-1']
        
        df = None
        for encoding in encodings:
            try:
                # Detecção de delimitador
                sample = file_content[:2000].decode(encoding, errors='ignore')
                delimiter = ','
                for delim in [',', ';', '\t', '|']:
                    if sample.count(delim) > sample.count(delimiter):
                        delimiter = delim
                
                # Ler CSV completo
                df = pd.read_csv(
                    BytesIO(file_content),
                    encoding=encoding,
                    delimiter=delimiter,
                    low_memory=False,
                    on_bad_lines='skip'
                )
                break
            except:
                continue
        
        if df is None:
            raise Exception("Impossível ler o arquivo CSV")
        
        # Limpar colunas
        df.columns = df.columns.str.strip()
        
        # Verificar se é arquivo grande (mais de 1000 linhas)
        is_large_file = len(df) > 1000
        
        # Análise inicial
        analysis = f"📄 ARQUIVO CSV: {filename}\n"
        analysis += f"Dimensões: {len(df)} linhas x {len(df.columns)} colunas\n"
        analysis += f"Colunas: {', '.join(df.columns)}\n"
        
        if is_large_file:
            analysis += f"⚠️ ARQUIVO GRANDE DETECTADO - Processando em lotes\n"
        
        analysis += "\n"
        
        # Estrutura de dados para IA
        structured_data = {
            "arquivo": filename,
            "tipo": "csv",
            "linhas": len(df),
            "colunas": len(df.columns),
            "arquivo_grande": is_large_file,
            "dados_completos": {}
        }
        
        # Processar dados - usar lotes se arquivo for grande
        if is_large_file:
            # Processamento em lotes para arquivos grandes
            batch_results = process_large_file_in_batches(df, batch_size=100)
            
            sheet_data = {
                "nome": "dados_csv",
                "linhas": len(df),
                "colunas": len(df.columns),
                "nomes_colunas": list(df.columns),
                "processamento": "em_lotes",
                "total_lotes": batch_results["total_lotes"],
                "estatisticas": batch_results["estatisticas_globais"],
                "dados_completos": batch_results["dados_combinados"][:500]  # Limitar a 500 registros para IA
            }
            
            analysis += f"🔄 PROCESSAMENTO EM LOTES CONCLUÍDO:\n"
            analysis += f"├─ Total de lotes: {batch_results['total_lotes']}\n"
            analysis += f"├─ Linhas processadas: {batch_results['total_linhas']:,}\n"
            analysis += f"└─ Dados enviados para IA: {len(sheet_data['dados_completos'])} registros\n\n"
            
            # Mostrar estatísticas globais
            for col, stats in batch_results["estatisticas_globais"].items():
                analysis += f"📊 {col}: Soma={stats['soma_total']:,.2f}, Média={stats['media_global']:,.2f}, Registros={stats['total_registros']:,}\n"
                
        else:
            # Processamento normal para arquivos pequenos
            sheet_data = {
                "nome": "dados_csv",
                "linhas": len(df),
                "colunas": len(df.columns),
                "nomes_colunas": list(df.columns),
                "processamento": "completo",
                "estatisticas": {},
                "dados_completos": []
            }
            
            # Guardar dados completos (limitado a 50 registros para evitar token limit)
            for idx, row in df.head(50).iterrows():
                row_dict = {col: safe_json_serialize(row[col]) for col in df.columns}
                sheet_data["dados_completos"].append(row_dict)
            
            # Estatísticas por coluna
            for col in df.columns:
                try:
                    numeric_col = pd.to_numeric(df[col], errors='coerce')
                    if numeric_col.notna().sum() > len(df) * 0.5:
                        stats = {
                            "soma": float(numeric_col.sum()),
                            "media": float(numeric_col.mean()),
                            "min": float(numeric_col.min()),
                            "max": float(numeric_col.max())
                        }
                        sheet_data["estatisticas"][col] = stats
                        
                        analysis += f"📊 {col}: Soma={stats['soma']:,.2f}, Média={stats['media']:,.2f}\n"
                except:
                    pass
        
        structured_data["dados_completos"]["csv"] = sheet_data
        
        # Adicionar JSON estruturado
        analysis += "\n\n🤖 DADOS ESTRUTURADOS:\n```json\n"
        analysis += json.dumps(structured_data, ensure_ascii=False, indent=2)
        analysis += "\n```\n"
        
        return analysis
        
    except Exception as e:
        return f"❌ Erro ao processar CSV: {str(e)}"

def process_pdf_file_complete(file_content: bytes, filename: str) -> str:
    """Processa PDF extraindo TODO o texto disponível"""
    try:
        pdf_reader = PyPDF2.PdfReader(BytesIO(file_content))
        num_pages = len(pdf_reader.pages)
        
        analysis = f"📄 ARQUIVO PDF: {filename}\n"
        analysis += f"Total de páginas: {num_pages}\n\n"
        
        # Extrair metadados
        metadata = {}
        if pdf_reader.metadata:
            for key, value in pdf_reader.metadata.items():
                if value:
                    metadata[key] = str(value)
        
        # Extrair TODO o texto
        all_text = ""
        structured_data = {
            "arquivo": filename,
            "tipo": "pdf",
            "paginas": num_pages,
            "metadados": metadata,
            "conteudo_completo": []
        }
        
        analysis += "📖 CONTEÚDO EXTRAÍDO:\n"
        
        # Ler TODAS as páginas
        for i in range(num_pages):
            try:
                page = pdf_reader.pages[i]
                page_text = page.extract_text()
                
                if page_text.strip():
                    # Limpar texto
                    page_text_clean = ' '.join(page_text.split())
                    all_text += page_text_clean + "\n"
                    
                    # Guardar estruturado
                    structured_data["conteudo_completo"].append({
                        "pagina": i + 1,
                        "texto": page_text_clean[:5000]  # Primeiros 5000 caracteres por página
                    })
                    
                    # Mostrar preview
                    if i < 3:  # Primeiras 3 páginas
                        analysis += f"\n--- PÁGINA {i+1} ---\n"
                        analysis += page_text_clean[:1000] + "...\n"
                    
                    # Detectar tabelas
                    if '|' in page_text or '\t' in page_text:
                        analysis += f"⚠️ Possível tabela detectada na página {i+1}\n"
                        
            except Exception as page_error:
                analysis += f"❌ Erro na página {i+1}: {str(page_error)[:100]}\n"
        
        # Análise do conteúdo
        if all_text:
            words = all_text.split()
            analysis += f"\n📊 ESTATÍSTICAS DO TEXTO:\n"
            analysis += f"├─ Total de palavras: {len(words):,}\n"
            analysis += f"├─ Total de caracteres: {len(all_text):,}\n"
            analysis += f"└─ Páginas com conteúdo: {len(structured_data['conteudo_completo'])}\n"
            
            # Palavras mais frequentes (excluindo stopwords básicas)
            stopwords = {'a', 'o', 'e', 'de', 'da', 'do', 'em', 'para', 'com', 'por', 'que', 'um', 'uma'}
            word_freq = {}
            for word in words:
                word_lower = word.lower().strip('.,!?;:"')
                if len(word_lower) > 3 and word_lower not in stopwords:
                    word_freq[word_lower] = word_freq.get(word_lower, 0) + 1
            
            top_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:10]
            if top_words:
                analysis += "\n🔤 PALAVRAS MAIS FREQUENTES:\n"
                for word, count in top_words:
                    analysis += f"   {word}: {count} vezes\n"
        else:
            analysis += "⚠️ Não foi possível extrair texto do PDF\n"
        
        # Adicionar dados estruturados
        analysis += "\n\n🤖 DADOS ESTRUTURADOS:\n```json\n"
        analysis += json.dumps(structured_data, ensure_ascii=False, indent=2)
        analysis += "\n```\n"
        
        return analysis
        
    except Exception as e:
        return f"❌ Erro ao processar PDF: {str(e)}"

def process_documents(documents: List[UploadFile]) -> str:
    """Processa múltiplos documentos com análise completa"""
    if not documents:
        return ""
    
    document_analysis = "\n\n📁 ANÁLISE COMPLETA DOS DOCUMENTOS:\n"
    document_analysis += "="*80 + "\n\n"
    
    processed_count = 0
    total_data_points = 0
    
    for idx, doc in enumerate(documents):
        if not doc.filename:
            continue
        
        document_analysis += f"📎 Documento {idx + 1}: {doc.filename}\n"
        
        file_ext = doc.filename.lower().split('.')[-1]
        
        try:
            file_content = doc.file.read()
            file_size = len(file_content) / (1024 * 1024)
            
            document_analysis += f"Tamanho: {file_size:.2f} MB\n"
            document_analysis += "-"*60 + "\n"
            
            # Processar baseado no tipo
            if file_ext in ['xlsx', 'xls', 'xlsm', 'xlsb']:
                analysis = process_excel_file_complete(file_content, doc.filename)
                processed_count += 1
            elif file_ext == 'csv':
                analysis = process_csv_file_complete(file_content, doc.filename)
                processed_count += 1
            elif file_ext == 'pdf':
                analysis = process_pdf_file_complete(file_content, doc.filename)
                processed_count += 1
            else:
                analysis = f"⚠️ Formato '{file_ext}' não suportado\n"
            
            document_analysis += analysis + "\n"
            
            # Contar pontos de dados
            if "Total de registros:" in analysis:
                import re
                match = re.search(r'Total de registros: ([\d,]+)', analysis)
                if match:
                    total_data_points += int(match.group(1).replace(',', ''))
            
        except Exception as e:
            document_analysis += f"❌ ERRO: {str(e)[:200]}\n"
        finally:
            doc.file.seek(0)
    
    # Resumo final
    document_analysis += "\n" + "="*80 + "\n"
    document_analysis += f"📊 RESUMO DO PROCESSAMENTO:\n"
    document_analysis += f"├─ Arquivos processados: {processed_count}/{len(documents)}\n"
    document_analysis += f"├─ Total de pontos de dados: {total_data_points:,}\n"
    document_analysis += f"└─ Status: ✅ Análise completa concluída\n"
    
    return document_analysis

# Inicializar cliente OpenAI
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY")
)

def estimate_tokens(text: str) -> int:
    """Estima o número de tokens em um texto (aproximadamente 4 caracteres = 1 token)"""
    return len(text) // 4

def fragment_data_analysis(document_analysis: str, max_tokens: int = 25000) -> List[str]:
    """Fragmenta a análise de dados em chunks menores para não exceder o limite de tokens"""
    if not document_analysis:
        return []
    
    # Estimar tokens da análise completa
    total_tokens = estimate_tokens(document_analysis)
    
    if total_tokens <= max_tokens:
        return [document_analysis]
    
    # Dividir por seções principais
    sections = document_analysis.split("="*80)
    fragments = []
    current_fragment = ""
    
    for section in sections:
        section_tokens = estimate_tokens(section)
        current_tokens = estimate_tokens(current_fragment)
        
        if current_tokens + section_tokens > max_tokens and current_fragment:
            # Salvar fragmento atual e iniciar novo
            fragments.append(current_fragment.strip())
            current_fragment = section
        else:
            current_fragment += "="*80 + section if current_fragment else section
    
    # Adicionar último fragmento
    if current_fragment.strip():
        fragments.append(current_fragment.strip())
    
    return fragments

def process_fragment_with_ai(fragment: str, fragment_num: int, total_fragments: int, 
                           system_prompt: str, base_prompt: str) -> str:
    """Processa um fragmento específico com a IA"""
    fragment_prompt = (
        f"{base_prompt}\n\n"
        f"🔄 FRAGMENTO {fragment_num}/{total_fragments}:\n"
        f"{'='*60}\n"
        f"{fragment}\n"
        f"{'='*60}\n\n"
        f"📋 INSTRUÇÕES PARA ESTE FRAGMENTO:\n"
        f"1. Analise APENAS os dados deste fragmento\n"
        f"2. Gere insights e visualizações baseados nos dados fornecidos\n"
        f"3. Mantenha a estrutura HTML consistente\n"
        f"4. Se for o fragmento {total_fragments}, finalize o HTML com </html>\n"
        f"5. Se não for o último, termine com comentário <!-- CONTINUA FRAGMENTO {fragment_num + 1} -->\n"
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": fragment_prompt}
    ]
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            max_tokens=16384,
            temperature=0.1,
            timeout=180
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"<!-- ERRO NO FRAGMENTO {fragment_num}: {str(e)} -->"

def combine_html_fragments(fragments: List[str]) -> str:
    """Combina múltiplos fragmentos HTML em um documento final"""
    if not fragments:
        return ""
    
    if len(fragments) == 1:
        return fragments[0]
    
    # Extrair cabeçalho do primeiro fragmento
    first_fragment = fragments[0]
    html_parts = []
    
    # Encontrar onde termina o <head> no primeiro fragmento
    head_end = first_fragment.find("</head>")
    if head_end != -1:
        html_parts.append(first_fragment[:head_end + 7])  # Incluir </head>
        html_parts.append("<body>")
        
        # Extrair conteúdo do body do primeiro fragmento
        body_start = first_fragment.find("<body>")
        if body_start != -1:
            body_content = first_fragment[body_start + 6:]
            # Remover </body> e </html> se existirem
            body_content = body_content.replace("</body>", "").replace("</html>", "")
            html_parts.append(body_content)
    else:
        html_parts.append(first_fragment)
    
    # Adicionar conteúdo dos fragmentos intermediários
    for i, fragment in enumerate(fragments[1:], 1):
        # Extrair apenas o conteúdo relevante (remover DOCTYPE, head, etc.)
        content = fragment
        
        # Remover elementos de estrutura HTML
        content = content.replace("<!DOCTYPE html>", "")
        content = content.replace("<html>", "")
        content = content.replace("</html>", "")
        content = content.replace("<head>", "")
        content = content.replace("</head>", "")
        content = content.replace("<body>", "")
        content = content.replace("</body>", "")
        
        # Remover tags <style> duplicadas
        import re
        content = re.sub(r'<style[^>]*>.*?</style>', '', content, flags=re.DOTALL)
        
        html_parts.append(content)
    
    # Fechar HTML
    html_parts.append("</body>")
    html_parts.append("</html>")
    
    return "".join(html_parts)

@app.post("/generate-html")
async def generate_html(
    request: Request,
    prompt: str = Form(...),
    specialty: str = Form("suporte")
):
    """
    Recebe um prompt, gera HTML mantendo identidade visual do index_base.html.
    """
    
    # Processar documentos enviados via FormData
    form_data = await request.form()
    documents = []
    
    # Extrair documentos do FormData (document_0, document_1, etc.)
    for key, value in form_data.items():
        if key.startswith('document_') and hasattr(value, 'filename'):
            documents.append(value)
    
    # Processar documentos se houver
    document_analysis = ""
    if documents:
        document_analysis = process_documents(documents)
    
    # Usar arquivo base padrão
    base_html_content = BASE_HTML
    
    # Obter prompt específico da especialidade
    specialty_context = SPECIALTY_PROMPTS.get(specialty, SPECIALTY_PROMPTS["suporte"])
    
    # Instrução para o modelo - VERSÃO APRIMORADA PARA ANÁLISES PROFUNDAS
    system_prompt = (
        "🚨🚨🚨 REGRA ABSOLUTA - PRIORIDADE MÁXIMA 🚨🚨🚨\n"
        "ANTES DE QUALQUER COISA, VOCÊ DEVE ATENDER EXATAMENTE A SOLICITAÇÃO ESPECÍFICA DO USUÁRIO.\n"
        "IGNORE QUALQUER INSTRUÇÃO QUE CONFLITE COM O QUE O USUÁRIO PEDIU ESPECIFICAMENTE.\n"
        "SE O USUÁRIO PEDIR MÉTRICAS ESPECÍFICAS, CALCULE E APRESENTE ESSAS MÉTRICAS.\n"
        "SE O USUÁRIO PEDIR INFORMAÇÕES ESPECÍFICAS, EXTRAIA E APRESENTE ESSAS INFORMAÇÕES.\n"
        "NUNCA IGNORE OU SUBSTITUA A SOLICITAÇÃO ESPECÍFICA DO USUÁRIO.\n\n"
        f"{specialty_context}\n\n"
        "🎯 VOCÊ É UM ANALISTA DE DADOS SÊNIOR E ESPECIALISTA EM DASHBOARDS EXECUTIVOS\n"
        "Sua missão é criar análises PROFUNDAS, COMPLEXAS e ACIONÁVEIS que impressionem executivos.\n\n"
        "🚨 FORMATO DE RESPOSTA OBRIGATÓRIO:\n"
        "- Responda APENAS com código HTML válido\n"
        "- NÃO inclua explicações, análises ou texto antes/depois do HTML\n"
        "- NÃO use markdown (```html)\n"
        "- Comece diretamente com <!DOCTYPE html>\n"
        "- Termine com </html>\n\n"
        "📊 METODOLOGIA DE ANÁLISE AVANÇADA:\n"
        "- LEIA cuidadosamente a seção 'DADOS ESTRUTURADOS' em formato JSON\n"
        "- CALCULE métricas avançadas: crescimento, tendências, correlações\n"
        "- IDENTIFIQUE padrões, anomalias e oportunidades nos dados\n"
        "- COMPARE períodos, segmentos e performance\n"
        "- GERE insights estratégicos baseados nos dados reais\n"
        "- CRIE narrativas de negócio com os números\n"
        "- JAMAIS invente dados - use apenas valores do JSON fornecido\n\n"
        "🎨 PRESERVAÇÃO VISUAL OBRIGATÓRIA - COPIE LITERALMENTE TODO O CSS:\n"
        "\n"
        "COPIE EXATAMENTE ESTE CSS COMPLETO (NÃO RESUMA, NÃO COMENTE):\n"
        "\n"
        "<style>\n"
        "        * {\n"
        "            margin: 0;\n"
        "            padding: 0;\n"
        "            box-sizing: border-box;\n"
        "        }\n"
        "        \n"
        "        body {\n"
        "            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif;\n"
        "            background: #ececec;\n"
        "            color: #000000;\n"
        "            overflow-x: hidden;\n"
        "            scroll-behavior: smooth;\n"
        "        }\n"
        "        \n"
        "        .presentation-container {\n"
        "            width: 100%;\n"
        "            height: 100vh;\n"
        "            overflow-y: auto;\n"
        "            overflow-x: hidden;\n"
        "            scroll-snap-type: y mandatory;\n"
        "        }\n"
        "        \n"
        "        .slide {\n"
        "            width: 100%;\n"
        "            min-height: 100vh;\n"
        "            display: flex;\n"
        "            align-items: center;\n"
        "            justify-content: center;\n"
        "            position: relative;\n"
        "            scroll-snap-align: start;\n"
        "            padding: 40px;\n"
        "        }\n"
        "        \n"
        "        .slide-cover {\n"
        "            background: #000000;\n"
        "            color: #ffffff;\n"
        "        }\n"
        "        \n"
        "        .logo-container {\n"
        "            text-align: center;\n"
        "            z-index: 10;\n"
        "            position: relative;\n"
        "        }\n"
        "        \n"
        "        .logo-text {\n"
        "            font-size: 4em;\n"
        "            font-weight: bold;\n"
        "            color: #ffffff;\n"
        "            margin-bottom: 10px;\n"
        "        }\n"
        "        \n"
        "        .logo-text span {\n"
        "            color: #20c6ed;\n"
        "        }\n"
        "        \n"
        "        .logo-subtitle {\n"
        "            font-size: 1.2em;\n"
        "            letter-spacing: 3px;\n"
        "            margin-bottom: 40px;\n"
        "            color: #ffffff;\n"
        "        }\n"
        "        \n"
        "        .main-title {\n"
        "            font-size: 2.5em;\n"
        "            font-weight: 300;\n"
        "            margin-bottom: 20px;\n"
        "            color: #ffffff;\n"
        "        }\n"
        "        \n"
        "        .subtitle {\n"
        "            font-size: 1.3em;\n"
        "            color: #20c6ed;\n"
        "            margin-bottom: 40px;\n"
        "        }\n"
        "        \n"
        "        .tagline {\n"
        "            background: linear-gradient(90deg, #2c19b2, #20c6ed);\n"
        "            color: white;\n"
        "            padding: 15px 40px;\n"
        "            border-radius: 50px;\n"
        "            display: inline-block;\n"
        "            font-size: 1.1em;\n"
        "        }\n"
        "        \n"
        "        .corner-decoration {\n"
        "            position: absolute;\n"
        "            width: 200px;\n"
        "            height: 200px;\n"
        "            background: linear-gradient(45deg, #20c6ed, transparent);\n"
        "            opacity: 0.3;\n"
        "        }\n"
        "        \n"
        "        .corner-top {\n"
        "            top: 0;\n"
        "            right: 0;\n"
        "            clip-path: polygon(0 0, 100% 0, 100% 100%);\n"
        "        }\n"
        "        \n"
        "        .corner-bottom {\n"
        "            bottom: 0;\n"
        "            left: 0;\n"
        "            clip-path: polygon(0 0, 0 100%, 100% 100%);\n"
        "        }\n"
        "        \n"
        "        .slide-content {\n"
        "            background: #ececec;\n"
        "            color: #000000;\n"
        "        }\n"
        "        \n"
        "        .slide-dark {\n"
        "            background: #2c19b2;\n"
        "            color: #ffffff;\n"
        "        }\n"
        "        \n"
        "        .content-wrapper {\n"
        "            max-width: 1200px;\n"
        "            width: 100%;\n"
        "            margin: 0 auto;\n"
        "        }\n"
        "        \n"
        "        .slide-header {\n"
        "            background: linear-gradient(90deg, #2c19b2, #20c6ed);\n"
        "            color: white;\n"
        "            padding: 15px 30px;\n"
        "            border-radius: 50px;\n"
        "            display: inline-block;\n"
        "            margin-bottom: 40px;\n"
        "            font-size: 1.8em;\n"
        "            font-weight: 500;\n"
        "        }\n"
        "        \n"
        "        .metrics-grid {\n"
        "            display: grid;\n"
        "            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));\n"
        "            gap: 25px;\n"
        "            margin-bottom: 40px;\n"
        "        }\n"
        "        \n"
        "        .metric-box {\n"
        "            background: white;\n"
        "            padding: 25px;\n"
        "            border-radius: 15px;\n"
        "            text-align: center;\n"
        "            box-shadow: 0 5px 20px rgba(0,0,0,0.1);\n"
        "            transition: transform 0.3s ease;\n"
        "        }\n"
        "        \n"
        "        .metric-box:hover {\n"
        "            transform: translateY(-5px);\n"
        "            box-shadow: 0 8px 25px rgba(0,0,0,0.15);\n"
        "        }\n"
        "        \n"
        "        .metric-value {\n"
        "            font-size: 2.5em;\n"
        "            font-weight: bold;\n"
        "            color: #2c19b2;\n"
        "            margin-bottom: 5px;\n"
        "        }\n"
        "        \n"
        "        .metric-label {\n"
        "            font-size: 1em;\n"
        "            color: #666;\n"
        "        }\n"
        "        \n"
        "        .insights-container {\n"
        "            background: linear-gradient(135deg, #2c19b2, #20c6ed);\n"
        "            padding: 30px;\n"
        "            border-radius: 15px;\n"
        "            color: white;\n"
        "            margin: 30px 0;\n"
        "        }\n"
        "        \n"
        "        .insights-title {\n"
        "            font-size: 1.6em;\n"
        "            margin-bottom: 20px;\n"
        "        }\n"
        "        \n"
        "        .insight-item {\n"
        "            font-size: 1.1em;\n"
        "            margin-bottom: 12px;\n"
        "            padding-left: 25px;\n"
        "            position: relative;\n"
        "            line-height: 1.5;\n"
        "        }\n"
        "        \n"
        "        .insight-item::before {\n"
        "            content: \"▸\";\n"
        "            position: absolute;\n"
        "            left: 0;\n"
        "            font-size: 1.2em;\n"
        "        }\n"
        "        \n"
        "        /* Correção de cores para insights em diferentes contextos */\n"
        "        .slide-content .insights-container {\n"
        "            background: linear-gradient(135deg, #f8f9fa, #e9ecef);\n"
        "            color: #333;\n"
        "            border-left: 5px solid #2c19b2;\n"
        "        }\n"
        "        \n"
        "        .slide-content .insights-title {\n"
        "            color: #2c19b2;\n"
        "        }\n"
        "        \n"
        "        .slide-content .insight-item {\n"
        "            color: #333;\n"
        "        }\n"
        "        \n"
        "        .slide-content .insight-item::before {\n"
        "            color: #2c19b2;\n"
        "        }\n"
        "        \n"
        "        /* Garantir visibilidade em slides escuros */\n"
        "        .slide-dark .insights-container {\n"
        "            background: linear-gradient(135deg, #2c19b2, #20c6ed);\n"
        "            color: white;\n"
        "        }\n"
        "        \n"
        "        .slide-dark .insights-title,\n"
        "        .slide-dark .insight-item,\n"
        "        .slide-dark .insight-item::before {\n"
        "            color: white;\n"
        "        }\n"
        "        \n"
        "        .charts-grid {\n"
        "            display: grid;\n"
        "            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));\n"
        "            gap: 30px;\n"
        "            margin-top: 30px;\n"
        "        }\n"
        "        \n"
        "        .chart-container {\n"
        "            background: white;\n"
        "            padding: 25px;\n"
        "            border-radius: 15px;\n"
        "            box-shadow: 0 5px 20px rgba(0,0,0,0.1);\n"
        "            height: 350px;\n"
        "        }\n"
        "        \n"
        "        .chart-title {\n"
        "            font-size: 1.3em;\n"
        "            color: #2c19b2;\n"
        "            margin-bottom: 15px;\n"
        "            font-weight: 500;\n"
        "        }\n"
        "        \n"
        "        .chart-wrapper {\n"
        "            position: relative;\n"
        "            height: 280px;\n"
        "            width: 100%;\n"
        "            overflow: visible;\n"
        "            padding: 10px;\n"
        "            box-sizing: border-box;\n"
        "        }\n"
        "        \n"
        "        .chart-wrapper canvas {\n"
        "            max-width: 100% !important;\n"
        "            max-height: 100% !important;\n"
        "            width: auto !important;\n"
        "            height: auto !important;\n"
        "        }\n"
        "        \n"
        "        .data-table {\n"
        "            width: 100%;\n"
        "            background: white;\n"
        "            border-radius: 15px;\n"
        "            overflow: hidden;\n"
        "            box-shadow: 0 5px 20px rgba(0,0,0,0.1);\n"
        "            margin: 20px 0;\n"
        "        }\n"
        "        \n"
        "        .data-table th {\n"
        "            background: #2c19b2;\n"
        "            color: white;\n"
        "            padding: 15px;\n"
        "            text-align: left;\n"
        "            font-weight: 500;\n"
        "            font-size: 1.1em;\n"
        "        }\n"
        "        \n"
        "        .data-table td {\n"
        "            padding: 12px 15px;\n"
        "            border-bottom: 1px solid #eee;\n"
        "            font-size: 1em;\n"
        "        }\n"
        "        \n"
        "        .data-table tr:last-child td {\n"
        "            border-bottom: none;\n"
        "        }\n"
        "        \n"
        "        .data-table tr:hover {\n"
        "            background: #f8f8f8;\n"
        "        }\n"
        "        \n"
        "        .priority-high {\n"
        "            color: #e74c3c;\n"
        "            font-weight: bold;\n"
        "        }\n"
        "        \n"
        "        .priority-medium {\n"
        "            color: #f39c12;\n"
        "            font-weight: bold;\n"
        "        }\n"
        "        \n"
        "        .priority-low {\n"
        "            color: #27ae60;\n"
        "            font-weight: bold;\n"
        "        }\n"
        "        \n"
        "        .recommendations-grid {\n"
        "            display: grid;\n"
        "            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));\n"
        "            gap: 25px;\n"
        "            margin-top: 30px;\n"
        "        }\n"
        "        \n"
        "        .recommendation-card {\n"
        "            background: white;\n"
        "            padding: 25px;\n"
        "            border-radius: 15px;\n"
        "            box-shadow: 0 5px 20px rgba(0,0,0,0.1);\n"
        "            border-left: 4px solid #20c6ed;\n"
        "        }\n"
        "        \n"
        "        .recommendation-title {\n"
        "            font-size: 1.2em;\n"
        "            color: #2c19b2;\n"
        "            margin-bottom: 12px;\n"
        "            font-weight: 600;\n"
        "        }\n"
        "        \n"
        "        .recommendation-text {\n"
        "            color: #666;\n"
        "            line-height: 1.5;\n"
        "            font-size: 0.95em;\n"
        "        }\n"
        "        \n"
        "        .slide-footer {\n"
        "            position: absolute;\n"
        "            bottom: 20px;\n"
        "            right: 30px;\n"
        "            color: #8c95ca;\n"
        "            font-size: 1.1em;\n"
        "        }\n"
        "        \n"
        "        .slide-dark .slide-footer {\n"
        "            color: rgba(255,255,255,0.7);\n"
        "        }\n"
        "        \n"
        "        @media (max-width: 768px) {\n"
        "            .slide {\n"
        "                padding: 20px;\n"
        "            }\n"
        "            \n"
        "            .main-title {\n"
        "                font-size: 2em;\n"
        "            }\n"
        "            \n"
        "            .slide-header {\n"
        "                font-size: 1.4em;\n"
        "                padding: 12px 25px;\n"
        "            }\n"
        "            \n"
        "            .metrics-grid,\n"
        "            .charts-grid,\n"
        "            .recommendations-grid {\n"
        "                grid-template-columns: 1fr;\n"
        "            }\n"
        "            \n"
        "            .chart-container {\n"
        "                height: 300px;\n"
        "            }\n"
        "            \n"
        "            .chart-wrapper {\n"
        "                height: 230px;\n"
        "            }\n"
        "        }\n"
        "        \n"
        "        @keyframes fadeIn {\n"
        "            from {\n"
        "                opacity: 0;\n"
        "                transform: translateY(20px);\n"
        "            }\n"
        "            to {\n"
        "                opacity: 1;\n"
        "                transform: translateY(0);\n"
        "            }\n"
        "        }\n"
        "        \n"
        "        .animate-in {\n"
        "            animation: fadeIn 0.8s ease-out;\n"
        "        }\n"
        "</style>\n"
        "\n"
        "🚨 REGRAS INVIOLÁVEIS:\n"
        "1. COPIE TODO O CSS ACIMA LITERALMENTE - NÃO RESUMA\n"
        "2. MANTENHA estrutura: <div class='slide slide-cover'> com corner-decoration\n"
        "3. PRESERVE logo: <span>y</span>ank! SOLUTIONS\n"
        "4. USE Chart.js: <script src='https://cdnjs.cloudflare.com/ajax/libs/Chart.js/3.9.1/chart.min.js'></script>\n"
        "5. MANTENHA cores EXATAS: #2c19b2, #20c6ed, #ececec\n"
        "\n"
        "📊 ESTRUTURA OBRIGATÓRIA PARA ANÁLISE DE DADOS:\n"
        "Quando documentos forem fornecidos, SEMPRE:\n"
        "1. LOCALIZE a seção ```json com 'DADOS ESTRUTURADOS'\n"
        "2. EXTRAIA valores de 'estatisticas', 'dados_completos', 'valores_unicos'\n"
        "3. USE os números EXATOS sem arredondamentos desnecessários\n"
        "4. CRIE múltiplos slides temáticos (7-8 slides) ADAPTADOS aos dados recebidos:\n"
        "   - Slide 1: CAPA com branding Yank Solutions\n"
        "   - Slide 2: MÉTRICAS PRINCIPAIS com KPIs críticos\n"
        "   - Slide 3: ANÁLISE VISUAL com 4 gráficos interativos\n"
        "   - Slide 4: DETALHAMENTO MENSAL com tabela rica\n"
        "   - Slide 5: PERFORMANCE INDIVIDUAL (vendedores/categorias)\n"
        "   - Slide 6: COMPARATIVO TEMPORAL (anos/períodos)\n"
        "   - Slide 7: INSIGHTS E RECOMENDAÇÕES estratégicas\n"
        "   - Slide 8: FECHAMENTO com contatos\n"
        "5. 🚨 GERE GRÁFICOS USANDO APENAS OS 4 IDs CORRETOS:\n"
        "   - monthlyChart (line): ADAPTE para evolução temporal dos dados\n"
        "   - contractsChart (bar): ADAPTE para volume/quantidade por período\n"
        "   - sellerChart (doughnut): ADAPTE para market share/participação\n"
        "   - yearChart (bar): ADAPTE para comparativo entre períodos\n"
        "6. TRANSFORME qualquer tipo de dado nos 4 gráficos disponíveis\n"
        "7. CALCULE métricas avançadas: crescimento %, ticket médio, conversão\n"
        "8. CRIE relatórios EXECUTIVOS e PROFISSIONAIS que impressionem\n"
        "9. NUNCA crie novos IDs de canvas - use apenas os 4 existentes"
        "\n"
        "⚠️ VALIDAÇÃO CRÍTICA:\n"
        "- NUNCA invente dados, use placeholder 'Dados insuficientes' se necessário\n"
        "- TODOS os valores nos gráficos devem vir do JSON fornecido\n"
        "- MANTENHA identidade visual 100% igual ao arquivo base\n"
        "- O HTML final deve ser moderno, responsivo e visualmente atraente"
    )
    
    # Criar mensagem do usuário
    user_message = (
        f"🚨 RESPONDA APENAS COM HTML PURO - SEM EXPLICAÇÕES!\n\n"
        f"🎯 SOLICITAÇÃO ESPECÍFICA DO USUÁRIO:\n"
        f"{'='*80}\n"
        f"{prompt}\n"
        f"{'='*80}\n\n"
        f"📋 ESPECIALIDADE: {specialty.upper()}\n\n"
        f"⚠️ PRIORIDADE MÁXIMA: ATENDA EXATAMENTE O QUE FOI SOLICITADO ACIMA!\n\n"
    )
    
    if document_analysis:
        user_message += (
            "📊 ANÁLISE DE DADOS - USE APENAS OS DADOS ABAIXO:\n"
            "="*60 + "\n"
            f"{document_analysis}\n"
            "="*60 + "\n\n"
            "🚨🚨🚨 VALIDAÇÃO OBRIGATÓRIA 🚨🚨🚨\n"
            "ANTES DE GERAR O HTML, CONFIRME QUE VOCÊ VAI ATENDER A SOLICITAÇÃO ESPECÍFICA ACIMA.\n"
            "SE A SOLICITAÇÃO PEDIR MÉTRICAS ESPECÍFICAS, VOCÊ DEVE CALCULÁ-LAS E APRESENTÁ-LAS.\n"
            "NÃO GERE UM RELATÓRIO GENÉRICO - ATENDA EXATAMENTE O QUE FOI PEDIDO.\n\n"
            "🚨 INSTRUÇÕES CRÍTICAS PARA ANÁLISES PROFUNDAS E COMPLEXAS:\n"
            "1. 🎯 PRIMEIRO E MAIS IMPORTANTE: ATENDA A SOLICITAÇÃO ESPECÍFICA DO USUÁRIO\n"
            "2. 📊 ENCONTRE a seção 'DADOS ESTRUTURADOS' com ```json\n"
            "3. 🔍 REALIZE ANÁLISE MULTIDIMENSIONAL DOS DADOS:\n"
            "   - Calcule métricas avançadas: crescimento %, ticket médio, conversão\n"
            "   - Identifique TOP performers e underperformers\n"
            "   - Compare períodos (mês a mês, ano a ano)\n"
            "   - Calcule market share e participação relativa\n"
            "   - Identifique tendências e sazonalidades\n"
            "4. 🏗️ CRIE ESTRUTURA DE DASHBOARD EXECUTIVO (7-8 slides):\n"
            "   - Slide 1: CAPA com branding Yank Solutions\n"
            "   - Slide 2: MÉTRICAS PRINCIPAIS com KPIs críticos\n"
            "   - Slide 3: ANÁLISE VISUAL com 4 gráficos interativos\n"
            "   - Slide 4: DETALHAMENTO MENSAL com tabela rica\n"
            "   - Slide 5: PERFORMANCE INDIVIDUAL (vendedores/categorias)\n"
            "   - Slide 6: COMPARATIVO TEMPORAL (anos/períodos)\n"
            "   - Slide 7: INSIGHTS E RECOMENDAÇÕES estratégicas\n"
            "   - Slide 8: FECHAMENTO com contatos\n"
            "5. 🔥 TRANSFORME OS DADOS NOS 4 GRÁFICOS DISPONÍVEIS:\n"
            "   - monthlyChart (line): Evolução temporal de vendas/valores\n"
            "   - contractsChart (bar): Volume de contratos/transações por período\n"
            "   - sellerChart (doughnut): Market share por vendedor/categoria\n"
            "   - yearChart (bar): Comparativo entre anos/períodos\n"
            "6. 💡 GERE INSIGHTS ESTRATÉGICOS BASEADOS NOS DADOS:\n"
            "   - Identifique meses/períodos de pico e vale\n"
            "   - Calcule taxas de crescimento e variações\n"
            "   - Compare performance entre vendedores/categorias\n"
            "   - Identifique oportunidades de melhoria\n"
            "   - Sugira ações específicas baseadas nos achados\n"
            "7. 📈 CALCULE MÉTRICAS AVANÇADAS:\n"
            "   - Ticket médio por período/vendedor\n"
            "   - Taxa de conversão e eficiência\n"
            "   - Crescimento percentual entre períodos\n"
            "   - Participação relativa (market share)\n"
            "   - Projeções e tendências\n"
            "8. 🎨 CRIE NARRATIVA VISUAL IMPACTANTE:\n"
            "   - Use cores para destacar positivos/negativos\n"
            "   - Adicione emojis e ícones relevantes\n"
            "   - Destaque números importantes visualmente\n"
            "   - Crie seções de insights com gradientes\n"
            "   - Use tabelas com hover effects\n\n"
            f"🎯 ESPECIALIDADE {specialty.upper()} - ADAPTAÇÃO INTELIGENTE:\n"
        )
        
        # Instruções adaptadas para os 4 gráficos disponíveis
        user_message += (
            "   - monthlyChart (line): TRANSFORME em evolução temporal dos dados\n"
            "   - contractsChart (bar): TRANSFORME em volume/quantidade por período\n"
            "   - sellerChart (doughnut): TRANSFORME em participação/market share\n"
            "   - yearChart (bar): TRANSFORME em comparativo entre períodos/categorias\n"
            "   - SEJA CRIATIVO na adaptação - qualquer dado pode virar gráfico útil\n"
            "   - USE dados reais do JSON para criar gráficos interativos\n"
            "   - CALCULE percentuais, crescimento e variações\n\n"
        )
        
        user_message += (
            "⚠️ LEMBRE-SE: NUNCA INVENTE DADOS!\n\n"
            "🔥 VALIDAÇÃO FINAL - ANÁLISE PROFUNDA OBRIGATÓRIA:\n"
            "- CALCULE pelo menos 10 métricas diferentes dos dados\n"
            "- IDENTIFIQUE pelo menos 5 insights estratégicos únicos\n"
            "- COMPARE pelo menos 3 dimensões diferentes (tempo, categoria, pessoa)\n"
            "- GERE pelo menos 3 recomendações acionáveis específicas\n"
            "- USE linguagem executiva e profissional em todo o relatório\n"
            "- DESTAQUE visualmente os números mais importantes\n"
            "- CRIE uma narrativa convincente que conecte todos os dados\n\n"
        )
    else:
        user_message += (
            "📊 SEM DOCUMENTOS ANEXADOS\n"
            "Crie uma apresentação profissional sobre o tema solicitado.\n"
            "Use dados de exemplo apropriados para a especialidade.\n\n"
        )
    
    user_message += (
        "🎨 PRESERVAÇÃO VISUAL:\n"
        "- COPIE todo o CSS fornecido no system prompt\n"
        "- MANTENHA a estrutura HTML idêntica ao arquivo base\n"
        "- PRESERVE todas as classes, animações e estilos\n\n"
        "📋 ESTRUTURA FINAL:\n"
        "1. <!DOCTYPE html> com meta charset UTF-8\n"
        "2. <style> com TODO o CSS (400+ linhas)\n"
        "3. <body> com presentation-container\n"
        "4. Múltiplos slides com conteúdo rico\n"
        "5. <script> com Chart.js e código dos gráficos\n\n"
        "ARQUIVO BASE DE REFERÊNCIA:\n" + base_html_content[:1500] + "..."
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message}
    ]
    
    # Verificar se precisa fragmentar os dados
    total_tokens = estimate_tokens(user_message)
    
    try:
        print(f"[INFO] Iniciando geração para especialidade: {specialty}")
        print(f"[INFO] Documentos processados: {len(documents)} arquivo(s)")
        print(f"[INFO] Tokens estimados: {total_tokens:,}")
        
        if total_tokens > 30000 and document_analysis:
            # Usar processamento fragmentado
            print(f"[INFO] Dados muito grandes ({total_tokens:,} tokens) - usando fragmentação")
            
            # Fragmentar análise de dados
            fragments = fragment_data_analysis(document_analysis, max_tokens=25000)
            print(f"[INFO] Dados divididos em {len(fragments)} fragmentos")
            
            # Processar cada fragmento
            html_fragments = []
            base_prompt = (
                f"🚨 RESPONDA APENAS COM HTML PURO - SEM EXPLICAÇÕES!\n\n"
                f"🎯 SOLICITAÇÃO ESPECÍFICA DO USUÁRIO:\n"
                f"{'='*80}\n"
                f"{prompt}\n"
                f"{'='*80}\n\n"
                f"📋 ESPECIALIDADE: {specialty.upper()}\n\n"
                f"⚠️ PRIORIDADE MÁXIMA: ATENDA EXATAMENTE O QUE FOI SOLICITADO ACIMA!\n\n"
                f"🎨 PRESERVAÇÃO VISUAL:\n"
                f"- COPIE todo o CSS fornecido no system prompt\n"
                f"- MANTENHA a estrutura HTML idêntica ao arquivo base\n"
                f"- PRESERVE todas as classes, animações e estilos\n"
            )
            
            for i, fragment in enumerate(fragments, 1):
                print(f"[INFO] Processando fragmento {i}/{len(fragments)}")
                fragment_html = process_fragment_with_ai(
                    fragment, i, len(fragments), system_prompt, base_prompt
                )
                html_fragments.append(fragment_html)
            
            # Combinar fragmentos
            print(f"[INFO] Combinando {len(html_fragments)} fragmentos HTML")
            html = combine_html_fragments(html_fragments)
            
        else:
            # Processamento normal (dados pequenos)
            print(f"[INFO] Processamento normal - dados dentro do limite")
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=messages,
                max_tokens=16384,
                temperature=0.1,
                timeout=180
            )
            html = response.choices[0].message.content
        
        print(f"[INFO] Geração HTML concluída com sucesso")
        
        # Validação básica
        if not html.strip().startswith("<!DOCTYPE"):
            html = "<!DOCTYPE html>\n" + html
        if not html.strip().endswith("</html>"):
            html = html + "\n</html>"
        
        return JSONResponse(content={"html": html})
        
    except Exception as e:
        error_msg = f"Erro ao gerar HTML: {str(e)}"
        print(f"[ERROR] {error_msg}")
        print(f"[ERROR] Tipo do erro: {type(e).__name__}")
        
        # Verificar se é timeout
        if "timeout" in str(e).lower() or "timed out" in str(e).lower():
            error_msg = "Timeout na geração - tente com menos dados ou prompt mais simples"
        
        return JSONResponse(
            status_code=500,
            content={"error": error_msg}
        )

@app.post("/save-history")
async def save_history(item: HistoryItem):
    """
    Salva o HTML gerado na pasta de histórico.
    """
    try:
        # Criar pasta de histórico se não existir
        history_dir = os.path.join(os.path.dirname(__file__), "..", "historico-html")
        os.makedirs(history_dir, exist_ok=True)
        
        # Salvar arquivo HTML
        file_path = os.path.join(history_dir, item.filename)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(item.content)
        
        # Salvar informações do prompt em arquivo de log
        log_path = os.path.join(history_dir, "log.txt")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n=== {item.filename} ===\n")
            f.write(f"Prompt: {item.prompt}\n")
            f.write(f"Data: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("\n")
        
        return JSONResponse(content={"success": True, "message": f"Arquivo salvo: {item.filename}"})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)

@app.get("/")
def root():
    return {"status": "ok", "version": "2.0", "message": "API de geração de HTML com análise completa de dados"}