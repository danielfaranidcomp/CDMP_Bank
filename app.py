import json
import os
import re
from datetime import date, datetime, timedelta   # NOVO: datetime e timedelta
from pathlib import Path
from decimal import Decimal, InvalidOperation

from flask import Flask, render_template, request, flash, redirect
from models.contas import Conta, ContaCorrente, ContaPoupanca
from models.clientes import Cliente
from models.agencia import Agencia
from models.transacoes import Transacoes
from models.relatorio import Relatorio           # NOVO


######### FUNÇÕES ÚTEIS #########

def verificarCpf(cpf):
    digitos = ''.join(c for c in str(cpf) if c.isdigit())

    if len(digitos) != 11 or digitos == digitos[0] * 11:
        return False

    def verificaAte(limite, digitos):
        soma = 0

        for i in range(limite):
            soma += int(digitos[i]) * (limite + 1 - i)

        resto = soma % 11
        digito = 0 if resto < 2 else 11 - resto

        return digito == int(digitos[limite])

    return verificaAte(9, digitos) and verificaAte(10, digitos)


def cpf_no_molde(cpf):
    digitos = ''.join(c for c in str(cpf) if c.isdigit())

    if len(digitos) != 11:
        return str(cpf).strip()

    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def buscar_conta(numero):
    numero = str(numero or '').strip().replace(' ', '')

    if not numero:
        return None

    conta = dict_contas.get(numero)

    if conta:
        return conta

    if numero.isdigit():
        encontradas = [
            conta for chave, conta in dict_contas.items()
            if chave.replace('-', '') == numero or chave.startswith(numero + '-')
        ]

        if len(encontradas) == 1:
            return encontradas[0]

    return None


def ler_valor(texto, permitir_zero=False, casas=2):
    texto = str(texto or '').upper().replace('R$', '').replace(' ', '')

    if not texto:
        return None, "informe um valor."

    if ',' in texto:
        texto = texto.replace('.', '').replace(',', '.')

    try:
        valor = Decimal(texto)

        if not valor.is_finite():
            return None, "o valor deve ser um número finito."

        if permitir_zero:
            if valor < 0:
                return None, "o valor não pode ser negativo."
        elif valor <= 0:
            return None, "o valor deve ser maior que zero."

        if valor.as_tuple().exponent < -casas:
            return None, f"o valor deve ter no máximo {casas} casas decimais."

        if valor > Decimal('1000000000'):
            return None, "valor acima do limite permitido."

    except (InvalidOperation, ValueError):
        return None, "valor inválido. Digite apenas números."

    return float(valor), None


######### DICIONÁRIOS E JSON #########

dict_agencias = {}
dict_clientes = {}
dict_contas = {}

CAMINHO_JSON = Path(__file__).resolve().parent / 'json' / 'dados_bancarios.json'


def finaliza_json():
    dados_json = [agencia.to_dict() for agencia in dict_agencias.values()]

    CAMINHO_JSON.parent.mkdir(parents=True, exist_ok=True)
    caminho_temporario = CAMINHO_JSON.with_suffix('.tmp')

    try:
        with open(caminho_temporario, 'w', encoding='utf-8') as f:
            json.dump(dados_json, f, indent=2, ensure_ascii=False)

        os.replace(caminho_temporario, CAMINHO_JSON)

    except OSError:
        if caminho_temporario.exists():
            caminho_temporario.unlink()
        raise


def inicializa_json():
    dict_agencias.clear()
    dict_clientes.clear()
    dict_contas.clear()

    Cliente.registros.clear()
    ContaCorrente.relacao_chaves_pix.clear()
    Conta._ultimo_numero = 10000

    if not CAMINHO_JSON.exists():
        print("Arquivo de dados bancários não encontrado. Sistema iniciado sem dados.")
        return

    try:
        with open(CAMINHO_JSON, 'r', encoding='utf-8') as f:
            dados_bancarios = json.load(f)

        if not isinstance(dados_bancarios, list):
            raise ValueError("O arquivo JSON deve conter uma lista de agências.")

        for agencia in dados_bancarios:
            nova_agencia = Agencia(
                agencia["numero"],
                agencia["nome"],
                agencia["endereco"]
            )

            if nova_agencia.numero in dict_agencias:
                raise ValueError("Existe uma agência duplicada no arquivo JSON.")

            for cliente in agencia["clientes"]:
                cpf = cpf_no_molde(cliente["cpf"])

                if not verificarCpf(cpf):
                    raise ValueError(f"CPF inválido encontrado no JSON: {cpf}")

                novo_cliente = Cliente(
                    cliente["nome"],
                    cpf,
                    cliente["telefone"],
                    cliente["email"]
                )

                for conta in cliente["contas"]:
                    transacoes = [
                        Transacoes(trans["tipo"], trans["valor"], data=trans["data"]) for trans in conta["transacoes"]
                        ]
                    tipo = conta["tipo"]

                    if conta["numero"] in dict_contas:
                        raise ValueError(
                            f"Conta duplicada encontrada: {conta['numero']}"
                        )

                    if tipo == "ContaCorrente":
                        nova_conta = ContaCorrente(
                            saldo=conta["saldo"],
                            cliente=novo_cliente,
                            agencia=conta["agencia"],
                            limite_cheque_especial=conta["limiteChequeEspecial"],
                            tarifa_mensal=conta["tarifaMensal"],
                            chaves_pix=conta.get("chavesPix", []),
                            extrato=transacoes,
                            numero=conta["numero"]
                        )

                    elif tipo == "ContaPoupanca":
                        nova_conta = ContaPoupanca(
                            saldo=conta["saldo"],
                            cliente=novo_cliente,
                            agencia=conta["agencia"],
                            taxa_rendimento=conta["taxaRendimento"],
                            extrato=transacoes,
                            numero=conta["numero"]
                        )

                    else:
                        raise ValueError(
                            f"Tipo de conta desconhecido: {tipo}"
                        )

                    novo_cliente.adicionarConta(nova_conta)
                    dict_contas[nova_conta.numero] = nova_conta

                nova_agencia.adicionarCliente(novo_cliente)
                dict_clientes[novo_cliente.cpf] = novo_cliente

            dict_agencias[nova_agencia.numero] = nova_agencia

    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as erro:
        dict_agencias.clear()
        dict_clientes.clear()
        dict_contas.clear()

        Cliente.registros.clear()
        ContaCorrente.relacao_chaves_pix.clear()
        Conta._ultimo_numero = 10000

        raise RuntimeError(
            f"Não foi possível carregar os dados bancários: {erro}"
        ) from erro


inicializa_json()


######### CONFIGURAÇÃO DO FLASK #########

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'chave-desenvolvimento-cdmp-bank')


######### ROTAS #########

@app.route('/')
def index():
    modal_aberto = request.args.get('modal')

    return render_template(
        'index.html',
        modal_aberto=modal_aberto
    )


@app.route('/cadastrar-cliente', methods=['GET', 'POST'])
def cadastroCliente():
    if request.method == 'POST':
        try:
            nome = request.form.get('nome', '').strip().title()
            cpf = cpf_no_molde(request.form.get('cpf', ''))
            telefone = request.form.get('telefone', '').strip()
            email = request.form.get('email', '').strip()

            if not nome:
                flash("Erro: informe o nome do cliente.", "erro")
                return redirect('/cadastrar-cliente')

            if not verificarCpf(cpf):
                flash("Erro: o CPF informado é inválido.", "erro")
                return redirect('/cadastrar-cliente')

            if cpf in dict_clientes:
                flash("Erro: já existe um cliente cadastrado com esse CPF.", "erro")
                return redirect('/cadastrar-cliente')

            if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
                flash("Erro: informe um e-mail válido.", "erro")
                return redirect('/cadastrar-cliente')

            if not dict_agencias:
                flash("Erro: não existe nenhuma agência cadastrada.", "erro")
                return redirect('/cadastrar-cliente')

            agencia = dict_agencias.get("0001")

            if agencia is None:
                agencia = next(iter(dict_agencias.values()))

            novo_cliente = Cliente(nome, cpf, telefone, email)
            agencia.adicionarCliente(novo_cliente)
            dict_clientes[cpf] = novo_cliente

            flash(f"Sucesso: cliente de CPF {cpf} cadastrado no sistema.", "sucesso")
            return redirect('/cadastrar-cliente')

        except Exception as e:
            flash(f"Erro interno: {str(e)}", "erro")
            return redirect('/cadastrar-cliente')

    return render_template('cadastrar-cliente.html')


@app.route('/cadastrar-conta', methods=['GET', 'POST'])
def cadastroConta():
    if request.method == 'POST':
        try:
            cpf = cpf_no_molde(request.form.get('cpf-cliente', ''))
            tipo = request.form.get('tipo', '').strip()
            num_agencia = request.form.get('num-agencia', '').strip()

            saldo, erro = ler_valor(
                request.form.get('saldo'),
                permitir_zero=True
            )

            if erro:
                flash(f"Erro: saldo inválido. {erro}", "erro")
                return redirect('/cadastrar-conta')

            cliente = dict_clientes.get(cpf)
            agencia = dict_agencias.get(num_agencia)

            if not cliente or not agencia:
                flash("Erro: cliente ou agência informados não existem.", "erro")
                return redirect('/cadastrar-conta')

            if tipo == 'Corrente':
                limite, erro = ler_valor(
                    request.form.get('limite-cheque-especial'),
                    permitir_zero=True
                )

                if erro:
                    flash(f"Erro no limite do cheque especial: {erro}", "erro")
                    return redirect('/cadastrar-conta')

                tarifa, erro = ler_valor(
                    request.form.get('tarifa-mensal'),
                    permitir_zero=True
                )

                if erro:
                    flash(f"Erro na tarifa mensal: {erro}", "erro")
                    return redirect('/cadastrar-conta')

                nova_conta = ContaCorrente(
                    saldo,
                    cliente,
                    agencia.numero,
                    limite,
                    tarifa
                )

            elif tipo == 'Poupança':
                taxa, erro = ler_valor(
                    request.form.get('taxa-rendimento'),
                    permitir_zero=True,
                    casas=6
                )

                if erro:
                    flash(f"Erro na taxa de rendimento: {erro}", "erro")
                    return redirect('/cadastrar-conta')

                nova_conta = ContaPoupanca(
                    saldo,
                    cliente,
                    agencia.numero,
                    taxa
                )

            else:
                flash("Erro: tipo de conta inválido.", "erro")
                return redirect('/cadastrar-conta')

            if nova_conta.numero in dict_contas:
                raise ValueError("Já existe uma conta com esse número.")

            cliente.adicionarConta(nova_conta)
            dict_contas[nova_conta.numero] = nova_conta

            flash(
                f"Sucesso: conta de número {nova_conta.numero} cadastrada no sistema.",
                "sucesso"
            )

            return redirect('/cadastrar-conta')

        except Exception as e:
            flash(f"Erro interno: {str(e)}", "erro")
            return redirect('/cadastrar-conta')

    tipo_selecionado = request.args.get('tipo', 'Corrente')

    if tipo_selecionado not in ['Corrente', 'Poupança']:
        tipo_selecionado = 'Corrente'

    return render_template(
        'cadastrar-conta.html',
        tipo_selecionado=tipo_selecionado
    )


@app.route('/listar-clientes')
def listarClientes():
    busca = request.args.get('busca', '').strip().lower()
    cpf_editar = request.args.get('editar')

    clientes_dict = [
        cliente.to_dict()
        for cliente in dict_clientes.values()
    ]

    if busca:
        clientes_dict = [
            c for c in clientes_dict
            if busca in c['nome'].lower()
            or busca in c['cpf'].lower()
            or busca in c['email'].lower()
        ]

    cliente_obj = dict_clientes.get(cpf_editar) if cpf_editar else None
    cliente_editar = cliente_obj.to_dict() if cliente_obj else None

    return render_template(
        'listar-clientes.html',
        clientes=clientes_dict,
        busca=request.args.get('busca', '').strip(),
        cliente_editar=cliente_editar
    )


@app.route('/atualizar-cliente/<cpf>', methods=['POST'])
def atualizarCliente(cpf):
    try:
        cliente = dict_clientes.get(cpf)

        if not cliente:
            flash("Erro: cliente não encontrado.", "erro")
            return redirect('/listar-clientes')

        edit_nome = request.form.get('nome', '').strip().title()
        edit_telefone = request.form.get('telefone', '').strip()
        edit_email = request.form.get('email', '').strip()

        if not edit_nome:
            flash("Erro: informe o nome do cliente.", "erro")
            return redirect('/listar-clientes')

        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', edit_email):
            flash("Erro: informe um e-mail válido.", "erro")
            return redirect('/listar-clientes')

        cliente.atualizarCadastro(
            nome=edit_nome,
            telefone=edit_telefone,
            email=edit_email
        )

        flash("Sucesso: dados alterados com sucesso.", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/listar-clientes')


@app.route('/excluir-cliente/<cpf>', methods=['POST'])
def excluirCliente(cpf):
    try:
        cliente = dict_clientes.get(cpf)

        if not cliente:
            flash(f"Erro: cliente de CPF {cpf} não encontrado.", "erro")
            return redirect('/listar-clientes')

        for conta in cliente.getContas():
            if isinstance(conta, ContaCorrente):
                conta.removerTodasChavesPix()

            dict_contas.pop(conta.numero, None)
            cliente.removerConta(conta.numero)

        for agencia in dict_agencias.values():
            if cliente in agencia.clientes:
                agencia.removerCliente(cliente)
                break

        cliente.excluirRegistro()
        del dict_clientes[cpf]

        flash(
            f"Sucesso: cliente {cliente.nome} (CPF {cpf}) removido do sistema!",
            "sucesso"
        )

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/listar-clientes')


# NOVO: validação das datas do filtro do relatório
def data_valida(texto):
    # Aceita apenas datas no formato AAAA-MM-DD.
    try:
        datetime.strptime(texto, '%Y-%m-%d')
        return texto
    except (TypeError, ValueError):
        return None


# NOVO: rota do relatório com os gráficos
@app.route('/relatorio/<cpf>')
def relatorio(cpf):
    cliente = dict_clientes.get(cpf)

    if not cliente:
        flash("Erro: cliente não encontrado.", "erro")
        return redirect('/listar-clientes')

    de = data_valida(request.args.get('de', ''))
    ate = data_valida(request.args.get('ate', ''))

    if de and ate and de > ate:
        de, ate = ate, de

    periodo = request.args.get('periodo', 'mes')

    rel = Relatorio(cliente, de=de, ate=ate, periodo=periodo)

    hoje = date.today()
    atalhos = {
        'Últimos 30 dias': (hoje - timedelta(days=30)).isoformat(),
        'Últimos 90 dias': (hoje - timedelta(days=90)).isoformat(),
        'Último ano': (hoje - timedelta(days=365)).isoformat(),
    }

    return render_template(
        'relatorio.html',
        cliente=cliente,
        de=de or '',
        ate=ate or '',
        periodo=rel.periodo,
        hoje=hoje.isoformat(),
        atalhos=atalhos,
        resumo=rel.resumo(),
        grafico_pizza=rel.grafico_pizza(),
        grafico_barras=rel.grafico_barras(),
        grafico_saques=rel.grafico_saques(),
        grafico_linhas=rel.grafico_linhas(),
        grafico_tendencia=rel.grafico_tendencia(),
        tendencia=rel.tendencia()
    )


@app.route('/listar-contas')
def listarContas():
    filtro = request.args.get('filtro')
    busca = request.args.get('busca', '').strip().lower()
    num_gerenciar = request.args.get('gerenciar')
    meses = request.args.get('meses', type=int)

    contas_dict = [
        conta.to_dict(tipo_escrito_bonitinho=True)
        for conta in dict_contas.values()
    ]

    if filtro == 'positivo':
        contas_dict = [
            c for c in contas_dict
            if c['saldo'] > 0
        ]

    if busca:
        contas_dict = [
            c for c in contas_dict
            if busca in c['numero'].lower()
            or busca in str(c['agencia']).lower()
            or busca in c['tipo'].lower()
        ]

    conta_obj = dict_contas.get(num_gerenciar) if num_gerenciar else None

    conta_selecionada = (
        conta_obj.to_dict(tipo_escrito_bonitinho=True)
        if conta_obj else None
    )

    projecao = None

    if isinstance(conta_obj, ContaPoupanca) and meses is not None and meses > 0:
        try:
            projecao = conta_obj.consultar_projecao(meses)
        except ValueError as erro:
            flash(f"Erro: {erro}", "erro")

    return render_template(
        'listar-contas.html',
        contas=contas_dict,
        filtro=filtro,
        busca=request.args.get('busca', '').strip(),
        conta_selecionada=conta_selecionada,
        projecao=projecao,
        meses=meses
    )


@app.route('/cadastrar-pix/<numero>', methods=['POST'])
def cadastrarPix(numero):
    try:
        chave = request.form.get('chave', '').strip()
        conta = dict_contas.get(numero)

        if not conta:
            flash("Erro: a conta não existe.", "erro")

        elif not isinstance(conta, ContaCorrente):
            flash("Erro: somente contas correntes podem cadastrar chaves PIX.", "erro")

        elif not chave:
            flash("Erro: informe uma chave PIX válida.", "erro")

        elif conta.cadastrarChavePix(chave):
            flash("Sucesso: chave cadastrada com sucesso.", "sucesso")

        else:
            flash("Erro: a chave já consta no cadastro.", "erro")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/cobrar-tarifa/<numero>', methods=['POST'])
def cobrarTarifa(numero):
    try:
        conta = dict_contas.get(numero)

        if not conta:
            flash("Erro: a conta não existe.", "erro")

        elif not isinstance(conta, ContaCorrente):
            flash("Erro: tarifa mensal disponível somente para contas correntes.", "erro")

        else:
            conta.cobrarTarifaMensal()
            flash("Sucesso: tarifa mensal cobrada com sucesso.", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/aplicar-rendimento/<numero>', methods=['POST'])
def aplicarRendimento(numero):
    try:
        conta = dict_contas.get(numero)

        if not conta:
            flash("Erro: a conta não existe.", "erro")

        elif not isinstance(conta, ContaPoupanca):
            flash("Erro: rendimento disponível somente para contas poupança.", "erro")

        else:
            conta.aplicarRendimento()
            flash("Sucesso: rendimento aplicado com sucesso.", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/resgate-total/<numero>', methods=['POST'])
def resgateTotal(numero):
    try:
        conta = dict_contas.get(numero)

        if not conta:
            flash("Erro: a conta não existe.", "erro")

        elif not isinstance(conta, ContaPoupanca):
            flash("Erro: o resgate total está disponível somente para contas poupança.", "erro")

        else:
            conta.resgateTotal()
            flash("Sucesso: saldo integral resgatado com sucesso.", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/excluir-conta/<numero>', methods=['POST'])
def excluirConta(numero):
    try:
        conta = dict_contas.get(numero)

        if not conta:
            flash("Erro: a conta não existe.", "erro")
            return redirect('/listar-contas')

        if isinstance(conta, ContaCorrente):
            conta.removerTodasChavesPix()

        conta.cliente.removerConta(numero)
        del dict_contas[numero]

        flash(
            f"Sucesso: conta de número {numero} removida do sistema!",
            "sucesso"
        )

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/listar-contas')


@app.route('/listar-agencias')
def listarAgencias():
    agencias_dict = [
        agencia.to_dict()
        for agencia in dict_agencias.values()
    ]

    return render_template(
        'listar-agencias.html',
        agencias=agencias_dict
    )


@app.route('/dashboard')
def dashboard():
    numClientes = len(dict_clientes)
    numContas = len(dict_contas)
    numAgencias = len(dict_agencias)

    listaSaldos = []
    corrente = 0

    for conta in dict_contas.values():
        listaSaldos.append(float(conta.saldo))

        if conta.retornarTipo() == "Corrente":
            corrente += 1

    saldoTotal = sum(listaSaldos)
    saldoMedio = saldoTotal / numContas if numContas else 0
    maiorSaldo = max(listaSaldos, default=0)

    porcCorrente = corrente / numContas * 100 if numContas else 0
    porcPoupanca = 100 - porcCorrente if numContas else 0

    return render_template(
        'dashboard.html',
        numClientes=numClientes,
        numContas=numContas,
        numAgencias=numAgencias,
        saldoTotal=saldoTotal,
        saldoMedio=saldoMedio,
        maiorSaldo=maiorSaldo,
        porcCorrente=porcCorrente,
        porcPoupanca=porcPoupanca
    )


@app.route('/pix', methods=['POST'])
def pix():
    try:
        num_pagador = request.form.get('num-pagador', '').strip()
        pix_receptor = request.form.get('chave-pix', '').strip()

        if not num_pagador:
            flash("Erro: informe o número da conta pagadora.", "erro")
            return redirect('/?modal=transferencia')

        if not pix_receptor:
            flash("Erro: informe a chave PIX de quem vai receber.", "erro")
            return redirect('/?modal=transferencia')

        valor, erro_valor = ler_valor(request.form.get('valor'))

        if erro_valor:
            flash(f"Erro: {erro_valor}", "erro")
            return redirect('/?modal=transferencia')

        conta_pagadora = buscar_conta(num_pagador)

        if not conta_pagadora:
            flash(
                f"Erro: a conta pagadora '{num_pagador}' não foi encontrada.",
                "erro"
            )
            return redirect('/?modal=transferencia')

        if not isinstance(conta_pagadora, ContaCorrente):
            flash(
                "Erro: apenas contas correntes podem realizar transferências PIX.",
                "erro"
            )
            return redirect('/?modal=transferencia')

        status, msg = conta_pagadora.transferenciaPix(
            valor,
            pix_receptor
        )

        if not status:
            if msg.startswith("Chave pix inexistente") and buscar_conta(pix_receptor):
                msg = (
                    "Isso parece um número de conta. O PIX utiliza a chave cadastrada "
                    "(CPF, e-mail ou telefone) de quem vai receber."
                )

            flash(f"Erro: {msg}", "erro")
            return redirect('/?modal=transferencia')

        valor_br = f"{valor:.2f}".replace('.', ',')

        flash(
            f"Transferência de R$ {valor_br} para a chave {pix_receptor} realizada com sucesso!",
            "sucesso"
        )

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/?modal=transferencia')


@app.route('/deposito', methods=['POST'])
def deposito():
    try:
        num_conta = request.form.get('num-conta', '').strip()
        valor, erro = ler_valor(request.form.get('valor'))

        if erro:
            flash(f"Erro: {erro}", "erro")
            return redirect('/?modal=deposito')

        conta = buscar_conta(num_conta)

        if not conta:
            flash("Erro: a conta não existe.", "erro")
            return redirect('/?modal=deposito')

        conta.depositar(valor)

        flash("Depósito realizado com sucesso!", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/?modal=deposito')


@app.route('/saque', methods=['POST'])
def saque():
    try:
        num_conta = request.form.get('num-conta', '').strip()
        valor, erro = ler_valor(request.form.get('valor'))

        if erro:
            flash(f"Erro: {erro}", "erro")
            return redirect('/?modal=saque')

        conta = buscar_conta(num_conta)

        if not conta:
            flash("Erro: a conta não existe.", "erro")
            return redirect('/?modal=saque')

        if not conta.sacar(valor):
            flash("Erro: saldo insuficiente para realizar o saque.", "erro")
            return redirect('/?modal=saque')

        flash("Saque realizado com sucesso!", "sucesso")

    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/?modal=saque')


@app.route('/salvar-dados', methods=['POST'])
def salvar():
    try:
        finaliza_json()
        flash("Dados salvos com sucesso!", "sucesso")

    except Exception as e:
        flash(f"Erro ao salvar os dados: {str(e)}", "erro")

    return redirect('/')


if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')