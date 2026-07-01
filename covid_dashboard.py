import streamlit as st
import pandas as pd
import plotly.express as px
from snowflake.snowpark import Session
import warnings

# Ignorar alertas do pandas no terminal
warnings.filterwarnings('ignore')

# 1. Configuração da página (Deve ser o primeiro comando)
st.set_page_config(page_title="Dashboard COVID-19 OWID", page_icon="🦠", layout="wide")

# 2. Constante da URL do Dataset
CSV_URL = "https://raw.githubusercontent.com/owid/covid-19-data/master/public/data/owid-covid-data.csv"

# 3. Dicionário de Conexão com Snowflake lendo do secrets.toml
connection_parameters = {
    "user": st.secrets["snowflake"]["user"],
    "password": st.secrets["snowflake"]["password"],
    "account": st.secrets["snowflake"]["account"],
    "warehouse": st.secrets["snowflake"]["warehouse"],
    "database": st.secrets["snowflake"]["database"],
    "schema": st.secrets["snowflake"]["schema"],
    "role": st.secrets["snowflake"]["role"]
}

# 4. Inicializa o Session State para guardar a tabela lida do banco
if 'df_covid' not in st.session_state:
    st.session_state['df_covid'] = None

# --- SIDEBAR ---
st.sidebar.title("⚙️ Controles do Sistema")

# Botão 1: Processamento e Carga (ETL)
if st.sidebar.button("Carregar Dados no Snowflake"):
    with st.spinner("📥 Baixando arquivo CSV da origem..."):
        try:
            df_bruto = pd.read_csv(CSV_URL)
            
            # Filtro para reduzir tamanho do dataset e evitar estouro de memória
            paises_alvo = ['Brazil', 'United States', 'India', 'Germany', 'South Africa', 'Japan']
            df_filtrado = df_bruto[df_bruto['location'].isin(paises_alvo)].copy()
            df_filtrado = df_filtrado[df_filtrado['date'] >= '2021-01-01'].copy()
            
            # Padronizar colunas para maiúsculo (Boas práticas Snowflake)
            df_filtrado.columns = [col.upper() for col in df_filtrado.columns]

            st.sidebar.info("🔄 Conectando ao Snowflake...")
            session = Session.builder.configs(connection_parameters).create()
            
            # Forçando o contexto da sessão para evitar erros de TempStage
            session.use_warehouse(connection_parameters["warehouse"])
            session.use_database(connection_parameters["database"])
            session.use_schema(connection_parameters["schema"])
            
            st.sidebar.info("☁️ Gravando tabela no Data Warehouse...")
            # Envia via Snowpark criando ou substituindo a tabela
            session.write_pandas(df_filtrado, "COVID_DATA", auto_create_table=True, overwrite=True)
            
            st.sidebar.success("✅ Dados carregados com sucesso no Snowflake!")
            session.close()
        except Exception as e:
            st.sidebar.error(f"❌ Erro na carga: {e}")

# Botão 2: Leitura e Renderização
if st.sidebar.button("Carregar Dashboard"):
    with st.spinner("📊 Lendo dados do Snowflake..."):
        try:
            session = Session.builder.configs(connection_parameters).create()
            
            # Forçando o contexto da sessão na leitura
            session.use_warehouse(connection_parameters["warehouse"])
            session.use_database(connection_parameters["database"])
            session.use_schema(connection_parameters["schema"])
            
            # Lê a tabela gravada
            df_banco = session.table("COVID_DATA").to_pandas()
            
            # Retorna colunas para minúsculo para facilitar o uso no código
            df_banco.columns = [col.lower() for col in df_banco.columns]
            
            # Armazena em cache na sessão
            st.session_state['df_covid'] = df_banco
            
            st.sidebar.success("✅ Dashboard carregado na memória!")
            session.close()
        except Exception as e:
            st.sidebar.error(f"❌ Erro ao ler tabela: {e}. Verifique se você já executou o botão anterior.")

# --- CONTEÚDO PRINCIPAL ---
df_dash = st.session_state['df_covid']

if df_dash is not None and not df_dash.empty:
    st.title("🦠 Monitoramento Interativo COVID-19")
    st.markdown("Análise baseada nos dados globais da *Our World in Data*.")
    
    # Filtro Interativo
    paises_disponiveis = df_dash['location'].unique().tolist()
    paises_selecionados = st.multiselect("Selecione os países para análise:", paises_disponiveis, default=paises_disponiveis)
    
    # Aplica o filtro
    df_plot = df_dash[df_dash['location'].isin(paises_selecionados)].copy()
    
    if not df_plot.empty:
        # Extrair os valores MÁXIMOS acumulados de cada país (Resolve problema de assincronia e zeros)
        df_recentes = df_plot.groupby('location', as_index=False)[['total_cases', 'total_deaths', 'people_vaccinated', 'population']].max()
        
        # Tratamento de valores nulos (Protege o gráfico de dispersão contra o erro 'nan' no size)
        df_recentes = df_recentes.fillna(0)
        df_plot = df_plot.fillna(0)
        
        # 3 KPIs Superiores
        col1, col2, col3 = st.columns(3)
        total_casos = df_recentes['total_cases'].sum()
        total_obitos = df_recentes['total_deaths'].sum()
        total_vacinados = df_recentes['people_vaccinated'].sum()
        
        col1.metric("Total de Casos Confirmados", f"{total_casos:,.0f}".replace(',', '.'))
        col2.metric("Total de Óbitos Acumulados", f"{total_obitos:,.0f}".replace(',', '.'))
        col3.metric("População Vacinada (1ª Dose)", f"{total_vacinados:,.0f}".replace(',', '.'))
        
        st.divider()
        
        # Organizando as 4 Visualizações + Dados + Desafio em Abas
        tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
            "📈 Casos no Tempo", 
            "📊 Óbitos", 
            "🥧 Vacinação", 
            "🌌 Dispersão", 
            "🗃️ Dados Brutos", 
            "💻 Terminal SQL"
        ])
        
        with tab1:
            st.subheader("Evolução de Novos Casos por País")
            fig1 = px.line(df_plot, x='date', y='new_cases', color='location', title="Novos Casos Confirmados")
            st.plotly_chart(fig1, use_container_width=True)
            
        with tab2:
            st.subheader("Comparativo de Óbitos Totais")
            fig2 = px.bar(df_recentes, x='location', y='total_deaths', color='location', title="Óbitos Totais por País")
            st.plotly_chart(fig2, use_container_width=True)
            
        with tab3:
            st.subheader("Proporção de Vacinação")
            fig3 = px.pie(df_recentes, values='people_vaccinated', names='location', title="Pessoas com pelo menos 1 dose")
            st.plotly_chart(fig3, use_container_width=True)
            
        with tab4:
            st.subheader("Relação: População vs Total de Casos")
            fig4 = px.scatter(df_recentes, x='population', y='total_cases', size='total_cases', color='location', hover_name='location')
            st.plotly_chart(fig4, use_container_width=True)
            
        with tab5:
            st.subheader("Extração de Dados Brutos")
            st.dataframe(df_plot, use_container_width=True)
            # Botão de Exportação CSV
            csv = df_plot.to_csv(index=False).encode('utf-8')
            st.download_button(label="⬇️ Baixar Tabela em CSV", data=csv, file_name="covid_filtrado.csv", mime="text/csv")
            
        with tab6:
            st.subheader("Execução Dinâmica de SQL (Snowflake)")
            st.info("Digite instruções SQL puras para buscar dados diretamente da tabela 'COVID_DATA' no Data Warehouse.")
            user_query = st.text_area("Comando SQL:", "SELECT LOCATION, MAX(TOTAL_CASES) AS MAX_CASOS FROM COVID_DATA GROUP BY LOCATION;")
            
            if st.button("▶️ Executar Query"):
                try:
                    session = Session.builder.configs(connection_parameters).create()
                    session.use_warehouse(connection_parameters["warehouse"])
                    session.use_database(connection_parameters["database"])
                    session.use_schema(connection_parameters["schema"])
                    
                    df_sql = session.sql(user_query).to_pandas()
                    st.success("Query executada com sucesso!")
                    st.dataframe(df_sql, use_container_width=True)
                    session.close()
                except Exception as e:
                    st.error(f"Erro na execução da Query: {e}")
                    
    else:
        st.warning("⚠️ Selecione ao menos um país no filtro para exibir as análises.")

else:
    st.info("👈 Utilize o menu lateral para iniciar as operações. Primeiro faça a carga no Snowflake, depois carregue o Dashboard.")