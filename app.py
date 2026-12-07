import json
from flask import Flask, render_template, request, flash, redirect
from models.contas import ContaCorrente, ContaPoupanca
from models.clientes import Cliente
from models.agencia import Agencia
from datetime import date
from decimal import Decimal, InvalidOperation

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

def cpf_no_molde(cpf):
    # CORRIGIDO (erro 1): antes era `if len(cpf != 14):` -> `cpf != 14` virava um
    # booleano e len(bool) dava TypeError, quebrando todo cadastro de cliente/conta.
    # Agora: tira tudo que não é dígito e formata como 000.000.000-00.
    digitos = ''.join(c for c in str(cpf) if c.isdigit())
    if len(digitos) != 11:
        return str(cpf)  # deixa como veio; verificarCpf() vai recusar
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"

# procura uma conta aceitando pequenas diferenças de digitação:
# espaços nas pontas, número sem o hífen ("100203") ou só a base ("10020")
def buscar_conta(numero):
    numero = str(numero).strip().replace(' ', '')
    if not numero:
        return None
    conta = dict_contas.get(numero)
    if conta:
        return conta
    if numero.isdigit():
        for chave, conta in dict_contas.items():
            if chave.replace('-', '') == numero or chave.startswith(numero + '-'):
                return conta
    return None

# converte o texto digitado em valor em reais. Devolve (valor, mensagem_de_erro).
# Aceita "10.50" e "10,50" e recusa texto, nan/inf, zero, negativo e mais de 2 casas
def ler_valor(texto):
    texto = str(texto or '').upper().replace('R$', '').replace(' ', '')
    if not texto:
        return None, "informe o valor da transferência."
    if ',' in texto:  # formato brasileiro: 1.234,56
        texto = texto.replace('.', '').replace(',', '.')
    try:
        valor = Decimal(texto)
        if not valor.is_finite():
            raise InvalidOperation
        if valor <= 0:
            return None, "o valor da transferência deve ser maior que zero."
        # mais de 2 casas decimais: pode ser alguém escrevendo mil como "1.500"
        if valor.as_tuple().exponent < -2:
            return None, ("o valor deve ter no máximo 2 casas decimais (centavos). "
                          "Não use ponto para separar milhar: para R$ 1.500,00 digite 1500 ou 1500,00.")
        if valor > Decimal('1000000000'):
            return None, "valor acima do limite permitido para uma transferência."
    except InvalidOperation:
        return None, "valor inválido. Digite apenas números, por exemplo 150.50"
    return float(valor), None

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
                        nova_conta = ContaCorrente(conta["saldo"], novo_cliente, conta["agencia"], conta["limiteChequeEspecial"],
                                                conta["tarifaMensal"], chaves_pix=conta["chavesPix"], 
                                                extrato=conta["transacoes"], numero=conta["numero"])
                    else:
                        nova_conta = ContaPoupanca(conta["saldo"], novo_cliente, conta["agencia"], conta["taxaRendimento"], 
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
            cpf = cpf_no_molde(str(request.form.get('cpf')).strip())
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
            cpf = cpf_no_molde(str(request.form.get('cpf-cliente')))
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
                nova_conta = ContaCorrente(saldo, cliente, agencia.numero, limite_cheque_especial, tarifa_mensal)
            else:
                taxa_rendimento = float(request.form.get('taxa-rendimento'))
                nova_conta = ContaPoupanca(saldo, cliente, agencia.numero, taxa_rendimento)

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
        dict_contas[numero].cliente.removerConta(numero)
        del dict_contas[numero]
        flash(f"Sucesso: Conta de numero {numero} removida do sistema!", "sucesso")
        return redirect('/listar-contas')
    except Exception as e:
        flash(f"Erro interno: {str(e)}", "erro")
        return redirect('/listar-contas')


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
        num_pagador = str(request.form.get('num-pagador', '')).strip()
        pix_receptor = str(request.form.get('chave-pix', '')).strip()

        # campos em branco
        if not num_pagador:
            flash("Erro: informe o número da conta pagadora.", "erro")
            return redirect('/?modal=transferencia')
        if not pix_receptor:
            flash("Erro: informe a chave PIX de quem vai receber.", "erro")
            return redirect('/?modal=transferencia')

        # valor: texto, vírgula, nan/inf, zero, negativo, centavos a mais...
        valor, erro_valor = ler_valor(request.form.get('valor'))
        if erro_valor:
            flash(f"Erro: {erro_valor}", "erro")
            return redirect('/?modal=transferencia')

        # verifica se o pagador existe
        conta_pagadora = buscar_conta(num_pagador)
        if not conta_pagadora:
            flash(f"Erro: a conta pagadora '{num_pagador}' não foi encontrada. "
                  "Confira o número (exemplo: 10020-3).", "erro")
            return redirect('/?modal=transferencia')

        # só conta corrente possui chave/transferência pix
        if not isinstance(conta_pagadora, ContaCorrente):
            flash("Erro: apenas contas correntes podem realizar transferências PIX.", "erro")
            return redirect('/?modal=transferencia')

        # transferência
        status, msg = conta_pagadora.transferenciaPix(valor, str(date.today()), pix_receptor)

        # caso tenha dado errado
        if not status:
            # o usuário pode ter digitado o número de uma conta no lugar da chave
            if msg.startswith("Chave pix inexistente") and buscar_conta(pix_receptor):
                msg = ("Isso parece um número de conta. O PIX usa a chave cadastrada "
                       "(CPF, e-mail ou telefone) de quem vai receber.")
            flash(f"Erro: {msg}", "erro")
            return redirect('/?modal=transferencia')

        # sucesso
        valor_br = f"{valor:.2f}".replace('.', ',')
        flash(f"Transferência de R$ {valor_br} para a chave {pix_receptor} realizada com sucesso!", "sucesso")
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
    return redirect(g'/')   


if __name__ == '__main__':
    app.run(debug=True)