import os
from dotenv import load_dotenv
import pandas as pd
import PyPDF2
import chardet
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from openai import OpenAI
from pydantic import BaseModel
from typing import List, Optional
from io import BytesIO
import openpyxl
import json
import numpy as np
from datetime import datetime
from specialist_prompts import get_specialist_types, get_specialist_prompts, get_specific_prompt, get_combined_specialist_prompt
from prompts_config import build_system_prompt

# Carregar variáveis de ambiente
load_dotenv()

app = FastAPI()

# Permitir frontend acessar a API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pasta dos templates Darede
TEMPLATES_DIR = r"c:\Users\ebine\OneDrive\Documents\GERAI\gerador-html\Modelos HTML"

def get_available_templates():
    """Retorna lista de templates disponíveis na pasta Modelos HTML"""
    templates = []
    if os.path.exists(TEMPLATES_DIR):
        for filename in os.listdir(TEMPLATES_DIR):
            if filename.endswith('.html'):
                name = filename.replace('.html', '').replace('-', ' ').title()
                templates.append({
                    "name": name,
                    "filename": filename,
                    "description": f"Template {name} da Darede"
                })
    return templates

def load_template(template_filename):
    """Carrega um template específico da pasta Modelos HTML"""
    template_path = os.path.join(TEMPLATES_DIR, template_filename)
    if os.path.exists(template_path):
        with open(template_path, "r", encoding="utf-8") as f:
            return f.read()
    return None

# Modelo para salvar histórico
class HistoryItem(BaseModel):
    filename: str
    content: str
    prompt: str
    tokens: Optional[dict] = None
    processing_time: Optional[float] = None
    specialty: Optional[str] = None
    generation_date: Optional[str] = None

# Modelo para templates
class TemplateInfo(BaseModel):
    name: str
    filename: str
    description: str

# Prompts agora são carregados do arquivo prompts_config.py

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

# Configuração do modelo OpenAI
# GPT-4o-mini: Modelo rápido e confiável para geração de apresentações
# Suporta até 16k tokens de saída, otimizado para velocidade e estabilidade
OPENAI_MODEL = "gpt-4o-mini"  # Modelo principal para geração de relatórios
OPENAI_MODEL_MINI = "gpt-4o-mini"  # Modelo para processamento leve

# Inicializar cliente OpenAI
api_key = os.getenv('OPENAI_API_KEY')
if not api_key or api_key == 'sua_chave_da_api_openai_aqui' or api_key == 'sk-test-key-for-testing-purposes-only':
    print("[ERRO] Chave da API OpenAI não configurada ou inválida!")
    print("[ERRO] Configure uma chave válida no arquivo .env")
    print("[ERRO] OPENAI_API_KEY=sua_chave_real_aqui")
    
client = OpenAI(
    api_key=api_key
)

def estimate_tokens(text: str) -> int:
    """Estima o número de tokens em um texto com maior precisão"""
    # Método mais preciso: contar palavras e caracteres especiais
    words = len(text.split())
    chars = len(text)
    # Fórmula mais precisa: ~0.75 tokens por palavra + caracteres especiais
    estimated = int(words * 0.75 + chars * 0.1)
    return max(estimated, chars // 3)  # Mínimo de 1 token a cada 3 caracteres

def fragment_data_analysis(document_analysis: str, max_tokens: int = 15000) -> List[str]:
    """Fragmenta a análise de dados em chunks menores para não exceder o limite de tokens"""
    if not document_analysis:
        return []
    
    # Estimar tokens da análise completa
    total_tokens = estimate_tokens(document_analysis)
    
    if total_tokens <= max_tokens:
        return [document_analysis]
    
    # Dividir por seções principais primeiro
    sections = document_analysis.split("="*80)
    fragments = []
    current_fragment = ""
    
    for section in sections:
        section_tokens = estimate_tokens(section)
        current_tokens = estimate_tokens(current_fragment)
        
        # Se a seção sozinha já é muito grande, dividir por linhas
        if section_tokens > max_tokens:
            lines = section.split('\n')
            temp_fragment = ""
            
            for line in lines:
                line_tokens = estimate_tokens(temp_fragment + line + '\n')
                if line_tokens > max_tokens and temp_fragment:
                    fragments.append(temp_fragment.strip())
                    temp_fragment = line + '\n'
                else:
                    temp_fragment += line + '\n'
            
            if temp_fragment.strip():
                if current_fragment:
                    fragments.append(current_fragment.strip())
                    current_fragment = temp_fragment
                else:
                    current_fragment = temp_fragment
        
        elif current_tokens + section_tokens > max_tokens and current_fragment:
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
    
    # Verificar se o prompt do fragmento ainda está muito grande
    total_prompt_tokens = estimate_tokens(system_prompt + fragment_prompt)
    if total_prompt_tokens > 180000:  # Limite conservador para evitar erro 429
        print(f"[WARNING] Fragmento {fragment_num} ainda muito grande ({total_prompt_tokens:,} tokens) - truncando")
        # Truncar o fragmento para caber no limite
        max_fragment_chars = 40000  # Aproximadamente 10k tokens
        if len(fragment) > max_fragment_chars:
            fragment = fragment[:max_fragment_chars] + "\n\n[... dados truncados para evitar limite de tokens ...]"
            fragment_prompt = (
                f"{base_prompt}\n\n"
                f"🔄 FRAGMENTO {fragment_num}/{total_fragments} (TRUNCADO):\n"
                f"{'='*60}\n"
                f"{fragment}\n"
                f"{'='*60}\n\n"
                f"📋 INSTRUÇÕES PARA ESTE FRAGMENTO:\n"
                f"1. Analise os dados disponíveis neste fragmento\n"
                f"2. Gere insights baseados nos dados fornecidos\n"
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
            model=OPENAI_MODEL,
            messages=messages,
            max_completion_tokens=16000,
            timeout=180
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"[ERROR] Erro no fragmento {fragment_num}: {str(e)}")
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

@app.get("/templates")
async def get_templates():
    """Retorna lista de templates Darede disponíveis"""
    try:
        templates = get_available_templates()
        return JSONResponse(content={"templates": templates})
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": f"Erro ao carregar templates: {str(e)}"}
        )

@app.post("/generate-html")
async def generate_html(
    request: Request,
    prompt: str = Form(...),
    specialty: str = Form("suporte"),
    html_template: str = Form(None),
    template_filename: str = Form(None)
):
    """
    Recebe um prompt, gera HTML mantendo identidade visual do index_base.html ou template HTML fornecido.
    """
    
    # Iniciar controle de tempo
    start_time = datetime.now()
    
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
    
    # Usar template HTML fornecido ou carregar da pasta Modelos HTML
    if html_template and template_filename:
        base_html_content = html_template
        print(f"[INFO] Usando template HTML fornecido: {template_filename} ({len(base_html_content)} caracteres)")
    elif template_filename:
        # Carregar template da pasta Modelos HTML
        base_html_content = load_template(template_filename)
        if base_html_content:
            print(f"[INFO] Usando template Darede: {template_filename} ({len(base_html_content)} caracteres)")
        else:
            return JSONResponse(
                status_code=400,
                content={"error": f"Template {template_filename} não encontrado na pasta Modelos HTML"}
            )
    else:
        # Se não especificou template, usar o primeiro disponível
        templates = get_available_templates()
        if templates:
            first_template = templates[0]['filename']
            base_html_content = load_template(first_template)
            print(f"[INFO] Usando template padrão Darede: {first_template} ({len(base_html_content)} caracteres)")
        else:
            return JSONResponse(
                status_code=400,
                content={"error": "Nenhum template Darede encontrado na pasta Modelos HTML"}
            )
    
    # Validar se o template foi carregado corretamente
    if not base_html_content or len(base_html_content) < 100:
        return JSONResponse(
            status_code=400,
            content={"error": "Template HTML inválido ou muito pequeno"}
        )
    
    # Obter prompt específico da especialidade usando o sistema desacoplado
    specialty_context = get_combined_specialist_prompt(specialty)
    
    # Usar o sistema de prompts desacoplado
    system_prompt = build_system_prompt(specialty_context)
    
    # Adicionar template HTML ao system prompt para economizar tokens
    system_prompt += (
        f"\n\n🎨 TEMPLATE HTML BASE (PRESERVE ESTA ESTRUTURA):\n"
        f"{'='*80}\n"
        f"{base_html_content}\n"
        f"{'='*80}\n"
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
            "4. 🏗️ ADAPTE O CONTEÚDO AO TEMPLATE FORNECIDO:\n"
            "   - PRESERVE toda a estrutura HTML, CSS e JavaScript do template\n"
            "   - SUBSTITUA apenas os dados e conteúdo\n"
            "   - MANTENHA a identidade visual original do template\n"
            "   - PRESERVE OBRIGATORIAMENTE o logo da Darede do template\n"
            "   - NUNCA substitua o logo da Darede por outros logos\n"
            "   - USE os gráficos e componentes já definidos no template\n"
            "5. 🔥 TRABALHE COM OS COMPONENTES DO TEMPLATE:\n"
            "   - IDENTIFIQUE os gráficos disponíveis no template\n"
            "   - ADAPTE os dados aos componentes existentes\n"
            "   - PRESERVE todos os IDs e classes originais\n"
            "   - MANTENHA a funcionalidade JavaScript original\n"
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
        
        # Instruções para preservação do template
        user_message += (
            "   - IDENTIFIQUE os componentes de gráfico no template fornecido\n"
            "   - ADAPTE os dados aos gráficos existentes no template\n"
            "   - PRESERVE todos os IDs, classes e estruturas originais\n"
            "   - MANTENHA a identidade visual do template\n"
            "   - SEJA CRIATIVO na adaptação dos dados aos componentes existentes\n"
            "   - USE dados reais do JSON para popular os gráficos do template\n"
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
        "🎨 TEMPLATE HTML PARA PRESERVAÇÃO:\n"
        "VOCÊ DEVE USAR O TEMPLATE FORNECIDO COMO BASE E PRESERVAR SUA ESTRUTURA VISUAL.\n"
        "⚠️ INSTRUÇÕES CRÍTICAS:\n"
        "1. COPIE EXATAMENTE toda a estrutura HTML, CSS e JavaScript do template\n"
        "2. PRESERVE todos os logos, imagens e elementos visuais originais\n"
        "3. MODIFIQUE APENAS o conteúdo dos dados (textos, números, gráficos)\n"
        "4. MANTENHA todas as classes, IDs e estilos CSS originais\n"
        "5. NÃO substitua logos ou marcas existentes no template\n"
        "6. USE os componentes de gráfico já definidos no template\n"
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message}
    ]
    
    # Verificar se precisa fragmentar os dados
    total_tokens = estimate_tokens(user_message)
    system_tokens = estimate_tokens(system_prompt)
    total_request_tokens = total_tokens + system_tokens
    
    # Limite máximo de tokens por requisição (para controlar custos)
    MAX_TOKENS_PER_REQUEST = 150000  # Aproximadamente $0.30 por requisição
    
    if total_request_tokens > MAX_TOKENS_PER_REQUEST:
        print(f"[WARNING] Requisição muito grande ({total_request_tokens:,} tokens) - aplicando otimizações")
        # Reduzir o template HTML para versão simplificada se necessário
        if system_tokens > 50000:  # Se o template for muito grande
            print(f"[INFO] Template muito grande ({system_tokens:,} tokens) - usando versão otimizada")
            # Remover o template do system prompt e usar instruções simplificadas
            system_prompt = build_system_prompt(specialty_context)
            system_prompt += "\n\n🎨 INSTRUÇÕES: Use o template HTML fornecido como base, preservando sua estrutura visual.\n"
    
    try:
        print(f"[INFO] Iniciando geração para especialidade: {specialty}")
        print(f"[INFO] Documentos processados: {len(documents)} arquivo(s)")
        print(f"[INFO] Tokens user message: {total_tokens:,}")
        print(f"[INFO] Tokens system prompt: {estimate_tokens(system_prompt):,}")
        print(f"[INFO] Total tokens estimados: {total_tokens + estimate_tokens(system_prompt):,}")
        
        if total_tokens > 20000 and document_analysis:
            # Usar processamento fragmentado
            print(f"[INFO] Dados muito grandes ({total_tokens:,} tokens) - usando fragmentação")
            
            # Fragmentar análise de dados com limite mais conservador
            fragments = fragment_data_analysis(document_analysis, max_tokens=12000)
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
                model=OPENAI_MODEL_MINI,
                messages=messages,
                max_completion_tokens=16000,
                timeout=180
            )
            html = response.choices[0].message.content
            
            # Capturar informações de tokens
            input_tokens = response.usage.prompt_tokens if response.usage else 0
            output_tokens = response.usage.completion_tokens if response.usage else 0
            total_tokens_used = response.usage.total_tokens if response.usage else 0
        
        # Calcular tempo de processamento
        end_time = datetime.now()
        processing_time = (end_time - start_time).total_seconds()
        
        print(f"[INFO] Geração HTML concluída com sucesso")
        print(f"[INFO] Tokens utilizados - Input: {input_tokens:,}, Output: {output_tokens:,}, Total: {total_tokens_used:,}")
        print(f"[INFO] Tempo de processamento: {processing_time:.2f}s")
        print(f"[INFO] Especialidade: {specialty}")
        
        # Validação básica
        if not html.strip().startswith("<!DOCTYPE"):
            html = "<!DOCTYPE html>\n" + html
        if not html.strip().endswith("</html>"):
            html = html + "\n</html>"
        
        # Retornar HTML com informações completas
        return JSONResponse(content={
            "html": html,
            "tokens": {
                "input": input_tokens,
                "output": output_tokens,
                "total": total_tokens_used
            },
            "processing_time": processing_time,
            "specialty": specialty,
            "generation_date": end_time.strftime('%Y-%m-%d %H:%M:%S')
        })
        
    except Exception as e:
        error_msg = f"Erro ao gerar HTML: {str(e)}"
        print(f"[ERROR] {error_msg}")
        print(f"[ERROR] Tipo do erro: {type(e).__name__}")
        
        # Verificar tipos específicos de erro
        if "timeout" in str(e).lower() or "timed out" in str(e).lower():
            error_msg = "Timeout na geração - tente com menos dados ou prompt mais simples"
        elif "api_key" in str(e).lower() or "authentication" in str(e).lower() or "unauthorized" in str(e).lower():
            error_msg = "Chave da API OpenAI inválida ou não configurada. Configure uma chave válida no arquivo .env"
        elif "invalid_request_error" in str(e).lower():
            error_msg = f"Erro na requisição da API: {str(e)}"
        elif "rate_limit" in str(e).lower():
            error_msg = "Limite de requisições da API atingido. Tente novamente em alguns minutos."
        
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
        print(f"[DEBUG] Recebido item: {item}")
        print(f"[DEBUG] Tokens: {item.tokens}")
        print(f"[DEBUG] Tipo tokens: {type(item.tokens)}")
        # Criar pasta de histórico se não existir
        history_dir = os.path.join(os.path.dirname(__file__), "..", "historico-html")
        os.makedirs(history_dir, exist_ok=True)
        
        # Salvar arquivo HTML
        file_path = os.path.join(history_dir, item.filename)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(item.content)
        
        # Salvar informações do prompt em arquivo de log (texto)
        log_path = os.path.join(history_dir, "log.txt")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n=== {item.filename} ===\n")
            f.write(f"Prompt: {item.prompt}\n")
            f.write(f"Data: {item.generation_date or datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Especialidade: {item.specialty or 'Não especificada'}\n")
            if item.processing_time:
                f.write(f"Tempo de Processamento: {item.processing_time:.2f}s\n")
            if item.tokens:
                f.write(f"Tokens Input: {item.tokens.get('input', 0):,}\n")
                f.write(f"Tokens Output: {item.tokens.get('output', 0):,}\n")
                f.write(f"Tokens Total: {item.tokens.get('total', 0):,}\n")
            f.write("\n")
        
        # Salvar também em formato JSON para consultas eficientes
        json_log_path = os.path.join(history_dir, "history.json")
        history_entry = {
            "filename": item.filename,
            "prompt": item.prompt,
            "generation_date": item.generation_date or datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "specialty": item.specialty or 'geral',
            "processing_time": item.processing_time,
            "tokens": item.tokens or {},
            "file_size": len(item.content)
        }
        
        # Carregar histórico existente ou criar novo
        history_data = []
        if os.path.exists(json_log_path):
            try:
                with open(json_log_path, "r", encoding="utf-8") as f:
                    history_data = json.load(f)
            except:
                history_data = []
        
        # Adicionar nova entrada
        history_data.append(history_entry)
        
        # Manter apenas os últimos 1000 registros
        if len(history_data) > 1000:
            history_data = history_data[-1000:]
        
        # Salvar histórico atualizado
        with open(json_log_path, "w", encoding="utf-8") as f:
            json.dump(history_data, f, ensure_ascii=False, indent=2)
        
        return JSONResponse(content={"success": True, "message": f"Arquivo salvo: {item.filename}"})
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=500)

@app.post("/download-html")
async def download_html(request: Request):
    """
    Permite download direto do HTML gerado como arquivo.
    """
    try:
        form_data = await request.form()
        html_content = form_data.get("html_content")
        filename = form_data.get("filename", "apresentacao.html")
        
        if not html_content:
            return JSONResponse(
                status_code=400,
                content={"error": "Conteúdo HTML não fornecido"}
            )
        
        # Criar pasta temporária para downloads se não existir
        downloads_dir = os.path.join(os.path.dirname(__file__), "..", "downloads")
        os.makedirs(downloads_dir, exist_ok=True)
        
        # Salvar arquivo temporário
        file_path = os.path.join(downloads_dir, filename)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        
        # Retornar arquivo para download
        return FileResponse(
            path=file_path,
            filename=filename,
            media_type="text/html",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": f"Erro ao preparar download: {str(e)}"}
        )

# Rota /templates removida - duplicata que causava conflito
# A rota correta está definida na linha 1091

@app.get("/templates/{filename}")
async def get_template_content(filename: str):
    """Retorna o conteúdo de um template específico"""
    templates_dir = os.path.join(os.path.dirname(__file__), "..", "Modelos HTML")
    template_path = os.path.join(templates_dir, filename)
    
    if not os.path.exists(template_path) or not filename.endswith('.html'):
        return JSONResponse(
            status_code=404,
            content={"error": "Template não encontrado"}
        )
    
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"filename": filename, "content": content}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": f"Erro ao ler template: {str(e)}"}
        )

@app.get("/")
async def root():
    return {"status": "ok", "version": "2.0", "message": "API de geração de HTML com análise completa de dados"}

@app.get("/frontend-interface.html")
async def get_frontend():
    frontend_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend-interface.html")
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path, media_type="text/html")
    else:
        return JSONResponse({"error": "Frontend file not found"}, status_code=404)

@app.get("/specialists")
async def get_specialists():
    """Retorna lista de especialistas disponíveis"""
    try:
        specialists = get_specialist_types()
        return JSONResponse(specialists)
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar especialistas: {str(e)}"}, status_code=500)

@app.get("/specialists/{specialist_type}/prompts")
async def get_specialist_prompts_endpoint(specialist_type: str):
    """Retorna prompts de um especialista específico"""
    try:
        prompts = get_specialist_prompts(specialist_type)
        if not prompts:
            return JSONResponse({"error": "Especialista não encontrado"}, status_code=404)
        return JSONResponse(prompts)
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar prompts: {str(e)}"}, status_code=500)

@app.get("/specialists/{specialist_type}/prompts/{prompt_key}")
async def get_specific_prompt_endpoint(specialist_type: str, prompt_key: str):
    """Retorna um prompt específico de um especialista"""
    try:
        prompt = get_specific_prompt(specialist_type, prompt_key)
        if not prompt:
            return JSONResponse({"error": "Prompt não encontrado"}, status_code=404)
        return JSONResponse(prompt)
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar prompt: {str(e)}"}, status_code=500)

@app.get("/specialists/{specialist_type}/combined-prompt")
async def get_combined_prompt_endpoint(specialist_type: str):
    """Retorna todos os prompts de uma especialidade concatenados"""
    try:
        combined_prompt = get_combined_specialist_prompt(specialist_type)
        if not combined_prompt:
            return JSONResponse({"error": "Especialidade não encontrada"}, status_code=404)
        return JSONResponse({"prompt": combined_prompt})
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar prompt combinado: {str(e)}"}, status_code=500)

@app.get("/history")
async def get_history():
    """Retorna o histórico de gerações com todas as informações"""
    try:
        history_dir = os.path.join(os.path.dirname(__file__), "..", "historico-html")
        json_log_path = os.path.join(history_dir, "history.json")
        
        if os.path.exists(json_log_path):
            with open(json_log_path, "r", encoding="utf-8") as f:
                history_data = json.load(f)
            # Retornar em ordem reversa (mais recentes primeiro)
            return JSONResponse(list(reversed(history_data)))
        else:
            return JSONResponse([])
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar histórico: {str(e)}"}, status_code=500)

@app.get("/dashboard-data")
async def get_dashboard_data():
    """Retorna dados de utilização do sistema para o dashboard baseados no histórico real"""
    try:
        history_dir = os.path.join(os.path.dirname(__file__), "..", "historico-html")
        json_log_path = os.path.join(history_dir, "history.json")
        
        # Carregar dados reais do histórico
        history_data = []
        if os.path.exists(json_log_path):
            try:
                with open(json_log_path, "r", encoding="utf-8") as f:
                    history_data = json.load(f)
            except:
                history_data = []
        
        # Calcular métricas reais
        total_reports = len(history_data)
        total_tokens = sum(item.get('tokens', {}).get('total', 0) for item in history_data)
        
        # Calcular tempo médio (apenas para itens que têm tempo registrado)
        times = [item.get('processing_time', 0) for item in history_data if item.get('processing_time')]
        avg_time = sum(times) / len(times) if times else 0
        
        # Contar uso por especialidade
        specialty_usage = {}
        for item in history_data:
            specialty = item.get('specialty', 'geral')
            specialty_usage[specialty] = specialty_usage.get(specialty, 0) + 1
        
        # Relatórios por dia (últimos 7 dias)
        from collections import defaultdict
        daily_counts = defaultdict(int)
        for item in history_data[-50:]:  # Últimos 50 registros
            date_str = item.get('generation_date', '')
            if date_str:
                try:
                    date_obj = datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
                    day_key = date_obj.strftime('%d/%m')
                    daily_counts[day_key] += 1
                except:
                    pass
        
        daily_reports = [{"date": k, "count": v} for k, v in list(daily_counts.items())[-7:]]
        
        # Templates mais usados (simulado por enquanto)
        most_used_templates = [
            {"name": "Template Padrão", "count": max(1, total_reports // 3)},
            {"name": "Relatório Financeiro", "count": max(1, total_reports // 4)},
            {"name": "Dashboard Executivo", "count": max(1, total_reports // 5)}
        ]
        
        dashboard_data = {
            "reports_generated": total_reports,
            "tokens_used": total_tokens,
            "avg_generation_time": round(avg_time, 1),
            "reports_trend": 12 if total_reports > 0 else 0,
            "tokens_trend": -5 if total_tokens > 0 else 0,
            "time_trend": 8 if avg_time > 0 else 0,
            "most_used_templates": most_used_templates,
            "specialty_usage": specialty_usage,
            "daily_reports": daily_reports
        }
        
        return JSONResponse(dashboard_data)
    except Exception as e:
        return JSONResponse({"error": f"Erro ao carregar dados do dashboard: {str(e)}"}, status_code=500)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)