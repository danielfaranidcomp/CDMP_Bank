import json
from flask import Flask, render_template, request, flash, redirect
from models.contas import ContaCorrente, ContaPoupanca
from models.clientes import Cliente
from models.agencia import Agencia
from datetime import date

######### FUNÇÕES ÚTEIS #########
# verificador de cpf
def verificarCpf(cpf):
    digitos = list(filter(lambda x: x != '.' and x != '-', cpf))
    if len(digitos) != 11: return False
    def verificaAte(limite, digitos):
        soma = 0
        for i in range(0, limite):
            soma += int(digitos[i]) * (limite + 1 - i)
        resto = soma % 11
        return (resto < 2 and int(digitos[limite]) == 0) or (resto >= 2 and int(digitos[limite]) == 11 - resto)
    return verificaAte(9, digitos) and verificaAte(10, digitos)

# criando dicionarios com os objetos
dict_agencias = {}
dict_clientes = {}
dict_contas = {}

def finaliza_json():
    global dict_agencias
    dados_json = [agencia.to_dict() for agencia in dict_agencias.values()]
    with open('json/dados_bancarios.json', 'w', encoding="utf-8") as f:
        json.dump(dados_json, f, indent=2, ensure_ascii=False)

def inicializa_json():
    global lista_clientes, lista_contas, lista_agencias
    try:
        with open('json/dados_bancarios.json', 'r', encoding="utf-8") as f:
            dados_bancarios = json.load(f)
        # primeira "hierarquia" de dados_bancarios: agencia.
        for agencia in dados_bancarios:
            nova_agencia = Agencia(agencia["numero"], agencia["nome"], agencia["endereco"])

            # segunda "hierarquia": clientes
            for cliente in agencia["clientes"]:
                novo_cliente = Cliente(cliente["nome"], cliente["cpf"], cliente["telefone"],
                                        cliente["email"])

                # terceira "hierarquia": contas
                for conta in cliente["contas"]:
                    if conta["tipo"] == "ContaCorrente":
                        nova_conta = ContaCorrente(conta["saldo"], conta["agencia"], conta["limiteChequeEspecial"],
                                                conta["tarifaMensal"], chaves_pix=conta["chavesPix"], 
                                                extrato=conta["transacoes"], numero=conta["numero"])
                    else:
                        nova_conta = ContaPoupanca(conta["saldo"], conta["agencia"], conta["taxaRendimento"], 
                                                    extrato=conta["transacoes"], numero=conta["numero"])    
                    # add cada objeto
                    dict_contas[conta["numero"]] = nova_conta
                    novo_cliente.adicionarConta(nova_conta)

                # add cada cliente
                dict_clientes[cliente["cpf"]] = novo_cliente
                nova_agencia.adicionarCliente(novo_cliente)

            # add cada agencia
            dict_agencias[agencia["numero"]] = nova_agencia
    except():
        print("vixe")

inicializa_json()



######### ROTAS #########

app = Flask(__name__)
app.secret_key = 'naomehackeia'


# rota do index
@app.route('/')
def index():
    modal_aberto = request.args.get('modal')
    return render_template('index.html', modal_aberto=modal_aberto)


@app.route('/cadastrar-cliente', methods=['GET', 'POST'])
def cadastroCliente():
    if request.method == 'POST':
        try:
            # pega os dados
            nome = str(request.form.get('nome')).title().strip()
            cpf = str(request.form.get('cpf')).strip()
            telefone = str(request.form.get('telefone')).strip()
            email = str(request.form.get('email')).strip()

            # verificar cpf
            if not verificarCpf(cpf):
                flash(f"Erro: o cpf informado é inválido.", "erro")
                return redirect('/cadastrar-cliente')
            
            # como havia sido especificado que não haveria mais de uma agência,
            # vou só colocar na primeira que tiver :)
            novo_cliente = Cliente(nome, cpf, telefone, email)
            dict_agencias["0001"].adicionarCliente(novo_cliente)
            dict_clientes[cpf] = novo_cliente

            flash(f"Sucesso: cliente de cpf {cpf} cadastrado no sistema.", "sucesso")
            return redirect("/cadastrar-cliente")
        except Exception as e:
            flash(f"Erro interno: {str(e)}", "erro")
            return redirect('/cadastrar-cliente')
    else:
        return render_template('cadastrar-cliente.html')


@app.route('/cadastrar-conta', methods=['GET', 'POST'])
def cadastroConta():
    if request.method == 'POST':
        try:
            cpf = str(request.form.get('cpf-cliente'))
            saldo = float(request.form.get('saldo'))
            tipo = str(request.form.get('tipo'))
            num_agencia = str(request.form.get('num-agencia'))

            cliente = dict_clientes.get(cpf)
            agencia = dict_agencias.get(num_agencia)

            # verifica existencia do cliente e da agencia
            if not cliente or not agencia:
                flash("Erro: Cliente ou Agência informado(s) não existe(m).", "erro")
                return redirect('/cadastrar-conta')

            # vamos criar o objeto agora
            if tipo == 'Corrente':
                limite_cheque_especial = float(request.form.get('limite-cheque-especial'))
                tarifa_mensal = float(request.form.get('tarifa-mensal'))
                nova_conta = ContaCorrente(saldo, agencia.numero, limite_cheque_especial, tarifa_mensal)
            else:
                taxa_rendimento = float(request.form.get('taxa-rendimento'))
                nova_conta = ContaPoupanca(saldo, agencia.numero, taxa_rendimento)

            # faz as adições
            dict_contas[nova_conta.numero] = nova_conta
            cliente.adicionarConta(nova_conta)

            # pronto
            flash(f"Sucesso: Conta de número {nova_conta.numero} cadastrada no sistema.", "sucesso")
            return redirect("/cadastrar-conta")
        except Exception as e:
            flash(f"Erro interno: {str(e)}", "erro")
            return redirect('/cadastrar-conta')
    else:
        tipo_selecionado = request.args.get('tipo', 'Corrente')
        if tipo_selecionado not in ['Corrente', 'Poupança']:
            tipo_selecionado = 'Corrente'
        return render_template('cadastrar-conta.html', tipo_selecionado=tipo_selecionado)


@app.route('/listar-clientes')
def listarClientes():
    busca = request.args.get('busca', '').strip().lower()
    cpf_editar = request.args.get('editar')

    clientes_dict = [cliente.to_dict() for cliente in dict_clientes.values()]

    if busca:
        clientes_dict = [
            c for c in clientes_dict
            if busca in c['nome'].lower() or busca in c['cpf'].lower() or busca in c['email'].lower()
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
        edit_nome = str(request.form.get('nome')).strip().title()
        edit_telefone = str(request.form.get('telefone')).strip()
        edit_email = str(request.form.get('email')).strip()

        dict_clientes[cpf].atualizarCadastro(nome=edit_nome, telefone=edit_telefone, email=edit_email)

        flash(f"Sucesso: Dados alterados com sucesso.", "sucesso")
        return redirect('/listar-clientes')
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/listar-clientes')


@app.route('/excluir-cliente/<cpf>', methods=['POST'])
def excluirCliente(cpf):
    try:
        cliente = dict_clientes.get(cpf)
        if not cliente:
            flash(f"Erro: Cliente de CPF {cpf} não encontrado.", "erro")
            return redirect('/listar-clientes')

        # remove as contas do cliente e limpa as chaves PIX associadas
        for conta in cliente.getContas():
            if isinstance(conta, ContaCorrente):
                chaves_para_remover = [
                    chave for chave, conta_pix in ContaCorrente.relacao_chaves_pix.items()
                    if conta_pix is conta
                ]
                for chave in chaves_para_remover:
                    del ContaCorrente.relacao_chaves_pix[chave]

            dict_contas.pop(conta.numero, None)

        # remove o cliente da agência correspondente
        for agencia in dict_agencias.values():
            if cliente in agencia.clientes:
                agencia.removerCliente(cpf)
                break

        # remove do dicionário global
        del dict_clientes[cpf]

        flash(f"Sucesso: Cliente {cliente.nome} (CPF {cpf}) removido do sistema!", "sucesso")
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")

    return redirect('/listar-clientes')


@app.route('/listar-contas')
def listarContas():
    filtro = request.args.get('filtro')
    busca = request.args.get('busca', '').strip().lower()
    num_gerenciar = request.args.get('gerenciar')
    meses = request.args.get('meses', type=int)

    contas_dict = [conta.to_dict(tipo_escrito_bonitinho=True) for conta in dict_contas.values()]

    if filtro == 'positivo':
        contas_dict = [c for c in contas_dict if c['saldo'] > 0]

    if busca:
        contas_dict = [
            c for c in contas_dict
            if busca in c['numero'].lower() or busca in str(c['agencia']).lower() or busca in c['tipo'].lower()
        ]

    conta_obj = dict_contas.get(num_gerenciar) if num_gerenciar else None
    conta_selecionada = conta_obj.to_dict(tipo_escrito_bonitinho=True) if conta_obj else None

    projecao = None
    if isinstance(conta_obj, ContaPoupanca) and meses and meses > 0:
        projecao = conta_obj.consultar_projecao(meses)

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
        chave = str(request.form.get('chave'))
        # chave inválida teste
        if not chave:
            flash("Erro! Chave inválida", "erro")
            return redirect(f'/listar-contas?gerenciar={numero}')

        # teste conta inválida
        conta = dict_contas.get(numero)
        if not conta:
            flash("Erro! A conta não existe!", "erro")
            return redirect(f'/listar-contas?gerenciar={numero}')

        # tenta cadastrar e já vaida
        if conta.cadastrarChavePix(chave):
            flash("Sucesso! Chave cadastrada com sucesso", "sucesso")
            return redirect(f'/listar-contas?gerenciar={numero}')
        flash("Erro! A chave já consta no cadastro", "erro")
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/cobrar-tarifa/<numero>', methods=['POST'])
def cobrarTarifa(numero):
    try:
        # teste conta inválida
        conta = dict_contas.get(numero)
        if not conta:
            flash("Erro! A conta não existe!", "erro")
            return redirect(f'/listar-contas?gerenciar={numero}')
        # cobra a tarifa
        conta.cobrarTarifaMensal(str(date.today()))
        flash("Sucesso! Tarifa mensal cobrada com sucesso", "sucesso")
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/aplicar-rendimento/<numero>', methods=['POST'])
def aplicarRendimento(numero):
    try:
        # teste conta inválida
        conta = dict_contas.get(numero)
        if not conta:
            flash("Erro! A conta não existe!", "erro")
            return redirect(f'/listar-contas?gerenciar={numero}')
        # aplica o rendimento
        conta.aplicarRendimento(str(date.today()))
        flash("Sucesso! Rendimento aplicado com sucesso", "sucesso")
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect(f'/listar-contas?gerenciar={numero}')


@app.route('/resgate-total/<numero>', methods=['POST'])
def resgateTotal(numero):
    try:
        # teste conta inválida
        conta = dict_contas.get(numero)
        if not conta:
            flash("Erro! A conta não existe!", "erro")
            return redirect(f'/listar-contas?gerenciar={numero}')
        # resgata tudo
        conta.resgateTotal(str(date.today()))
        flash("Sucesso! Saldo integral resgatado com sucesso", "sucesso")
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/listar-contas.html')


@app.route('/excluir-conta/<numero>', methods=['POST'])
def excluirConta(numero):
    try:
        dict_contas[numero].removerConta(dict_contas[numero])
        del dict_contas[numero]
        flash(f"Sucesso: Conta de numero {numero} removida do sistema!", "sucesso")
        return redirect('/listar-contas.html')
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/listar-contas.html')


@app.route('/listar-agencias')
def listarAgencias():
    agencias_dict = [agencia.to_dict() for agencia in dict_agencias.values()]
    return render_template('listar-agencias.html', agencias=agencias_dict)    


# dashboard agora!
@app.route('/dashboard')
def dashboard():
    # cálculos!
    numClientes = len(dict_clientes)
    numContas = len(dict_contas)
    numAgencias = len(dict_agencias)

    # vamos pegar todos os saldos e colocar numa lista e a partir disso tirar alguns dados
    # também fazer o cálculo da porcentagem de contas correntes e poupança. a porc de poupanca
    # se infere a partir de corrente
    listaSaldos = []
    corrente = 0

    for conta in dict_contas.values():
        listaSaldos.append(float(conta.saldo))
        if conta.retornarTipo() == "Corrente":
            corrente += 1 


    saldoTotal = sum(listaSaldos)
    saldoMedio = saldoTotal / numContas if numContas else 0
    maiorSaldo = max(listaSaldos)
    porcCorrente = corrente / numContas * 100 if numContas else 0
    porcPoupanca = 100 - porcCorrente

    return render_template('dashboard.html', numClientes=numClientes, numContas=numContas,
                           numAgencias=numAgencias, saldoTotal=saldoTotal, saldoMedio=saldoMedio, 
                           maiorSaldo=maiorSaldo, porcCorrente=porcCorrente, porcPoupanca=porcPoupanca)


# realizar transferência pix entre contas, ativada pelo envio do formulário
# as de saque e depósito adotarão comportamento semelhante.
@app.route('/pix', methods=['POST'])
def pix():
    try:
        # pega os valores
        num_pagador = str(request.form.get('num-pagador'))
        pix_receptor = str(request.form.get('chave-pix'))
        valor = float(request.form.get('valor'))

        # verificar se o valor não é zero ou menor
        if valor <= 0:
            flash("Erro: o valor da transferência deve ser maior que zero.", "erro")
            return redirect('/?modal=transferencia')

        # verifica se o pagador existe
        conta_pagadora = dict_contas.get(num_pagador)
        if not conta_pagadora:
            flash("Erro: O número de conta informado não consta no cadastro.", "erro")
            return redirect('/?modal=transferencia')

        # transferência
        status, msg = conta_pagadora.transferenciaPix(valor, str(date.today()), pix_receptor)

        # caso tenha dado errado
        if not status:
            flash(f"Erro: {msg}", "erro")
            return redirect('/?modal=transferencia')
        
        # sucesso
        flash("Transferência realizada com sucesso!", "sucesso")
        return redirect('/?modal=transferencia')       
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/?modal=transferencia')


@app.route('/deposito', methods=['POST'])
def deposito():
    try:
        # pega valores
        num_conta = str(request.form.get('num-conta'))
        valor = float(request.form.get('valor'))

        # deposito deve ser maior que zero
        if valor <= 0:
            flash("Erro: o valor do deposito deve ser maior que zero.", "erro")
            return redirect('/?modal=deposito')

        conta = dict_contas.get(num_conta)
        if not conta:
            flash("Erro: a conta não existe", "erro")
            return redirect('/?modal=deposito')

        # deposita
        conta.depositar(valor, str(date.today()))
        flash("Depósito realizado com sucesso!", "sucesso")
        return redirect('/?modal=deposito')        
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/?modal=deposito')


@app.route('/saque', methods=['POST'])
def saque():
    try:
        # pega valores
        num_conta = str(request.form.get('num-conta'))
        valor = float(request.form.get('valor'))

        # saque deve ser maior que zero
        if valor <= 0:
            flash("Erro: o valor do saque deve ser maior que zero.", "erro")
            return redirect('/?modal=saque')

        conta = dict_contas.get(num_conta)
        if not conta:
            flash("Erro: a conta não existe", "erro")
            return redirect('/?modal=saque')

        # saque
        conta.sacar(valor, str(date.today()))
        flash("Saque realizado com sucesso!", "sucesso")
        return redirect('/?modal=saque')          
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/?modal=saque')


@app.route('/salvar-dados', methods=['POST'])
def salvar():
    finaliza_json()
    flash("Dados salvos com sucesso!", "sucesso")
    return redirect('/')   


if __name__ == '__main__':
    app.run(debug=True)

