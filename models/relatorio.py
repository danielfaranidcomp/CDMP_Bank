import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import statsmodels.api as sm

# Tipos de transação que aumentam ou diminuem o saldo da conta.
ENTRADAS = {'DEPOSITO', 'PIX_RECEBIDO', 'RENDIMENTO'}
SAIDAS = {'SAQUE', 'PIX_ENVIADO', 'PAGAMENTO'}

NOMES_TIPOS = {
    'DEPOSITO': 'Depósito',
    'PIX_RECEBIDO': 'PIX recebido',
    'RENDIMENTO': 'Rendimento',
    'SAQUE': 'Saque',
    'PIX_ENVIADO': 'PIX enviado',
    'PAGAMENTO': 'Tarifa mensal',
}

PERIODOS_VALIDOS = {
    'mes': ('M', 'Mês'),
    'semana': ('W', 'Semana'),
    'dia': ('D', 'Dia'),
}

COLUNAS = ['conta', 'tipo', 'valor', 'data', 'sinal', 'ordem']


def _estilo(fig, titulo):
    # Visual escuro, combinando com o restante do sistema.
    fig.update_layout(
        template='plotly_dark',
        title=titulo,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=40, r=20, t=60, b=40),
        font=dict(family='Inter, sans-serif'),
        legend_title_text=''
    )
    return fig


def _agrupar_data(serie_datas, periodo):
    freq, _ = PERIODOS_VALIDOS.get(periodo, ('M', 'Mês'))
    if freq == 'D':
        return serie_datas.dt.strftime('%Y-%m-%d')
    if freq == 'W':
        return serie_datas.dt.to_period('W').apply(lambda p: p.start_time.strftime('%Y-%m-%d'))
    return serie_datas.dt.to_period('M').astype(str)


class Relatorio:
    """Gera os gráficos e o resumo de movimentação de um cliente.

    'de' e 'ate' (formato AAAA-MM-DD) filtram o período analisado.
    'periodo' ('mes', 'semana' ou 'dia') define o agrupamento temporal nos gráficos.
    """

    def __init__(self, cliente, de=None, ate=None, periodo='mes'):
        self.cliente = cliente
        self.de = pd.to_datetime(de, errors='coerce') if de else None
        if pd.isna(self.de):
            self.de = None

        ate_dt = pd.to_datetime(ate, errors='coerce') if ate else None
        if ate_dt is not None and not pd.isna(ate_dt):
            # Se vier apenas a data (00:00:00), estende até o fim do dia.
            if ate_dt.hour == 0 and ate_dt.minute == 0 and ate_dt.second == 0:
                ate_dt = ate_dt + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
            self.ate = ate_dt
        else:
            self.ate = None

        self.periodo = periodo if periodo in PERIODOS_VALIDOS else 'mes'
        self._primeiro_grafico = True

    # ---------- apoio ----------

    def _html(self, fig):
        # A biblioteca JS do Plotly só precisa ser carregada uma vez na página.
        html = fig.to_html(
            full_html=False,
            include_plotlyjs='cdn' if self._primeiro_grafico else False,
            config={'displayModeBar': False, 'responsive': True}
        )
        self._primeiro_grafico = False
        return html

    def _transacoes(self):
        linhas = []

        for conta in self.cliente.getContas():
            for ordem, t in enumerate(conta.extrato):
                if t.tipo in ENTRADAS:
                    sinal = 1
                elif t.tipo in SAIDAS:
                    sinal = -1
                else:
                    continue

                linhas.append({
                    'conta': conta.numero,
                    'tipo': t.tipo,
                    'valor': float(t.valor),
                    'data': t.data,
                    'sinal': sinal,
                    'ordem': ordem
                })

        df = pd.DataFrame(linhas, columns=COLUNAS)
        df['data'] = pd.to_datetime(df['data'], errors='coerce')

        return df.dropna(subset=['data'])

    def _filtrar(self, df):
        if self.de is not None:
            df = df[df['data'] >= self.de]

        if self.ate is not None:
            df = df[df['data'] <= self.ate]

        return df

    # ---------- resumo ----------

    def resumo(self):
        df = self._filtrar(self._transacoes())

        entradas = df.loc[df['sinal'] > 0, 'valor'].sum()
        saidas = df.loc[df['sinal'] < 0, 'valor'].sum()
        saques = df.loc[df['tipo'] == 'SAQUE', 'valor'].sum()

        return {
            'saldo_total': round(sum(c.saldo for c in self.cliente.getContas()), 2),
            'entradas': round(float(entradas), 2),
            'saidas': round(float(saidas), 2),
            'saques': round(float(saques), 2),
            'qtd_transacoes': int(len(df)),
        }

    # ---------- gráficos ----------

    def grafico_pizza(self):
        """Distribuição do patrimônio entre as contas do cliente (saldo atual)."""
        nomes = []
        valores = []

        for conta in self.cliente.getContas():
            # Conta no cheque especial (saldo negativo) não entra na pizza.
            if conta.saldo > 0:
                nomes.append(f"{conta.retornarTipo()} {conta.numero}")
                valores.append(conta.saldo)

        if not valores:
            return None

        fig = px.pie(names=nomes, values=valores, hole=0.3)
        fig.update_traces(hovertemplate='%{label}<br>R$ %{value:,.2f}<extra></extra>')

        return self._html(_estilo(fig, 'Distribuição do patrimônio entre as contas'))

    def grafico_barras(self):
        """Valor movimentado por período, separado por tipo de transação."""
        df = self._filtrar(self._transacoes())

        if df.empty:
            return None

        _, rotulo_periodo = PERIODOS_VALIDOS[self.periodo]
        df = df.copy()
        df['periodo'] = _agrupar_data(df['data'], self.periodo)

        agrupado = df.groupby(['periodo', 'tipo'], as_index=False)['valor'].sum()
        agrupado['Tipo'] = agrupado['tipo'].map(NOMES_TIPOS).fillna(agrupado['tipo'])
        agrupado = agrupado.sort_values('periodo')

        fig = px.bar(
            agrupado, x='periodo', y='valor', color='Tipo', barmode='group',
            labels={'periodo': rotulo_periodo, 'valor': 'Valor (R$)'},
            color_discrete_map={
                'Depósito': '#4CAF50',
                'PIX recebido': '#8bff9d',
                'Rendimento': '#2196F3',
                'Saque': '#ac3737',
                'PIX enviado': '#ff9800',
                'Tarifa mensal': '#9c27b0',
            }
        )
        fig.update_xaxes(type='category')
        fig.update_yaxes(tickprefix='R$ ')

        return self._html(_estilo(fig, f'Movimentação por {rotulo_periodo.lower()} (saques, depósitos e PIX)'))

    def grafico_saques(self):
        """Análise dedicada dos saques realizados no período selecionado."""
        df = self._filtrar(self._transacoes())
        df_saques = df[df['tipo'] == 'SAQUE'].copy()

        if df_saques.empty:
            return None

        _, rotulo_periodo = PERIODOS_VALIDOS[self.periodo]
        df_saques['periodo'] = _agrupar_data(df_saques['data'], self.periodo)

        agrupado = (
            df_saques.groupby(['periodo', 'conta'], as_index=False)
            .agg(valor=('valor', 'sum'), quantidade=('valor', 'count'))
            .sort_values('periodo')
        )

        fig = px.bar(
            agrupado,
            x='periodo',
            y='valor',
            color='conta',
            barmode='group',
            custom_data=['quantidade'],
            labels={'periodo': rotulo_periodo, 'valor': 'Total sacado (R$)', 'conta': 'Conta'},
            color_discrete_sequence=['#ff6b6b', '#ac3737', '#ff9800', '#e57373']
        )
        fig.update_traces(
            hovertemplate=(
                f'{rotulo_periodo}: %{{x}}<br>'
                'Conta: %{fullData.name}<br>'
                'Total sacado: R$ %{y:,.2f}<br>'
                'Qtd. de saques: %{customdata[0]}<extra></extra>'
            )
        )
        fig.update_xaxes(type='category')
        fig.update_yaxes(tickprefix='R$ ')

        return self._html(_estilo(fig, f'Análise de saques por {rotulo_periodo.lower()}'))

    def grafico_linhas(self):
        """Evolução do saldo ao longo do tempo, por conta e no total.

        O saldo do passado é reconstruído a partir do saldo atual,
        desfazendo as transações do extrato de trás para frente.
        """
        df = self._transacoes()

        if df.empty:
            return None

        series = {}

        for conta in self.cliente.getContas():
            d = df[df['conta'] == conta.numero].sort_values(
                ['data', 'ordem'], kind='stable'
            )

            if d.empty:
                continue

            variacao = d['sinal'] * d['valor']
            saldo_inicial = round(conta.saldo - variacao.sum(), 2)
            saldo = saldo_inicial + variacao.cumsum()

            # Fica com o último saldo de cada dia.
            por_dia = saldo.groupby(d['data'].dt.normalize()).last()

            series[f"{conta.retornarTipo()} {conta.numero}"] = (saldo_inicial, por_dia)

        if not series:
            return None

        datas = sorted(set().union(*[s[1].index for s in series.values()]))

        colunas_saldo = {}
        for nome, (saldo_inicial, por_dia) in series.items():
            colunas_saldo[nome] = por_dia.reindex(datas).ffill().fillna(saldo_inicial)

        tabela = pd.DataFrame(colunas_saldo, index=pd.DatetimeIndex(datas))
        tabela['Total'] = tabela.sum(axis=1)

        if self.de is not None:
            tabela = tabela[tabela.index >= self.de]

        if self.ate is not None:
            tabela = tabela[tabela.index <= self.ate]

        if tabela.empty:
            return None

        fig = go.Figure()

        for nome in tabela.columns:
            if nome == 'Total' and len(tabela.columns) == 2:
                continue  # com uma única conta, o total repetiria a mesma linha

            fig.add_trace(go.Scatter(
                x=tabela.index, y=tabela[nome].round(2), name=nome,
                mode='lines+markers',
                line=dict(dash='dash', width=3) if nome == 'Total' else None,
                hovertemplate='%{x|%d/%m/%Y}<br>R$ %{y:,.2f}<extra>' + nome + '</extra>'
            ))

        fig.update_xaxes(title='Período')
        fig.update_yaxes(title='Saldo (R$)', tickprefix='R$ ')

        return self._html(_estilo(fig, 'Evolução do saldo ao longo do tempo'))

    # ---------- tendência (regressão linear) ----------

    def _saldo_diario(self):
        """Saldo total do cliente em cada dia do calendário, no período filtrado."""
        df = self._transacoes()

        # Com movimentação em um único dia não há histórico para uma tendência.
        if df['data'].dt.normalize().nunique() < 2:
            return pd.Series(dtype=float)

        variacao = (df['sinal'] * df['valor']).groupby(df['data'].dt.normalize()).sum()

        # Dias sem transação entram com variação zero (o saldo se mantém).
        fim = max(variacao.index.max(), pd.Timestamp.today().normalize())
        dias = pd.date_range(variacao.index.min(), fim, freq='D')
        variacao = variacao.reindex(dias, fill_value=0.0)

        # Reconstrói o passado a partir do saldo atual de todas as contas.
        saldo_atual = sum(c.saldo for c in self.cliente.getContas())
        saldo = (saldo_atual - variacao.sum() + variacao.cumsum()).round(2)

        if self.de is not None:
            saldo = saldo[saldo.index >= self.de]

        if self.ate is not None:
            saldo = saldo[saldo.index <= self.ate]

        return saldo

    def tendencia(self):
        """Ajusta uma reta (OLS) ao saldo diário e devolve o diagnóstico.

        Retorna None se houver menos de 3 dias no período ou se todas as
        transações forem do mesmo dia.
        """
        saldo = self._saldo_diario()

        if len(saldo) < 3:
            return None

        # x = dias corridos desde o início do período.
        x = (saldo.index - saldo.index[0]).days.to_numpy(dtype=float)
        resultado = sm.OLS(saldo.to_numpy(), sm.add_constant(x)).fit()
        inclinacao = float(resultado.params[1])  # a de y = ax + b

        if round(inclinacao, 2) > 0:
            texto = f'Tendência POSITIVA. Crescimento médio de R$ {inclinacao:.2f}/dia.'
        elif round(inclinacao, 2) < 0:
            texto = f'Tendência NEGATIVA. Queda média de R$ {abs(inclinacao):.2f}/dia.'
        else:
            texto = 'Tendência ESTÁVEL. O saldo não variou de forma relevante.'

        return {
            'inclinacao': round(inclinacao, 2),
            'diagnostico': texto,
            'saldo': saldo,
            'reta': resultado.fittedvalues,
        }

    def grafico_tendencia(self):
        """Saldo total diário com a reta de regressão linear."""
        dados = self.tendencia()

        if dados is None:
            return None

        saldo = dados['saldo']
        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=saldo.index, y=saldo, name='Saldo diário', mode='markers',
            hovertemplate='%{x|%d/%m/%Y}<br>R$ %{y:,.2f}<extra></extra>'
        ))
        fig.add_trace(go.Scatter(
            x=saldo.index, y=dados['reta'], name='Tendência (OLS)', mode='lines',
            line=dict(color='red', width=3),
            hovertemplate='%{x|%d/%m/%Y}<br>R$ %{y:,.2f}<extra>Tendência</extra>'
        ))

        fig.update_xaxes(title='Data')
        fig.update_yaxes(title='Saldo total (R$)', tickprefix='R$ ')

        return self._html(_estilo(fig, 'Análise de tendência do saldo (regressão linear)'))