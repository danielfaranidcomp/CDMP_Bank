
import re
import math
from abc import ABC, abstractmethod


def normalizar_chave(chave):
    """Padroniza uma chave pix para comparação, ignorando diferenças de digitação."""
    texto = str(chave).strip()

    if '@' in texto:
        return texto.lower()

    if re.fullmatch(r'[\d\s().+\-]+', texto):
        digitos = re.sub(r'\D', '', texto)

        # Telefone digitado com código do país (+55).
        if len(digitos) == 13 and digitos.startswith('55'):
            digitos = digitos[2:]

        return digitos

    return texto.lower()


def validar_valor(valor, nome="valor", permitir_zero=False):
    # Impede que valores inválidos, infinitos ou NaN entrem nas operações bancárias.
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise TypeError(f"O {nome} deve ser um número válido.")

    try:
        valor = float(valor)
    except (OverflowError, ValueError):
        raise ValueError(f"O {nome} está fora do limite permitido.")

    if not math.isfinite(valor):
        raise ValueError(f"O {nome} deve ser um número finito.")

    if permitir_zero:
        if valor < 0:
            raise ValueError(f"O {nome} não pode ser negativo.")
    elif valor <= 0:
        raise ValueError(f"O {nome} deve ser maior que zero.")

    return round(valor, 2)


class Conta(ABC):
    _ultimo_numero = 10000

    def __init__(self, saldo, cliente, agencia, extrato=None, numero=None):
        saldo = validar_valor(saldo, "saldo", permitir_zero=True)

        if cliente is None:
            raise ValueError("A conta precisa estar vinculada a um cliente.")

        if not isinstance(agencia, str) or not agencia.strip():
            raise ValueError("A conta precisa estar vinculada a uma agência.")

        if numero is not None:
            if not isinstance(numero, str) or not numero.strip():
                raise ValueError("O número da conta é inválido.")

            numero = numero.strip()

            # Verifica se o número segue o formato utilizado pelo projeto.
            if not re.fullmatch(r'\d+-\d+', numero):
                raise ValueError("O número da conta está em um formato inválido.")

            base = int(numero.split('-')[0])

            if base > Conta._ultimo_numero:
                Conta._ultimo_numero = base

            self._numero = numero

        else:
            Conta._ultimo_numero += 1
            self._numero = f'{Conta._ultimo_numero}-{Conta._ultimo_numero % 9}'

        self._cliente = cliente
        self._saldo = saldo
        self._agencia = agencia.strip()

        if extrato is None:
            self._extrato = []
        elif isinstance(extrato, list):
            if not all(isinstance(transacao, dict) for transacao in extrato):
                raise TypeError("Cada lançamento do extrato deve ser um dicionário.")

            self._extrato = [transacao.copy() for transacao in extrato]
        else:
            raise TypeError("O extrato deve ser uma lista.")

    @abstractmethod
    def sacar(self, valor, data):
        pass

    @abstractmethod
    def retornarTipo(self):
        pass

    @abstractmethod
    def to_dict(self):
        pass

    @property
    def numero(self):
        return self._numero

    @property
    def saldo(self):
        return self._saldo

    @property
    def agencia(self):
        return self._agencia

    @property
    def cliente(self):
        return self._cliente

    def emitirExtrato(self):
        return [transacao.copy() for transacao in self._extrato]

    def _validar_data(self, data):
        if data is None or not str(data).strip():
            raise ValueError("A data da transação deve ser informada.")

        return str(data).strip()

    def depositar(self, valor, data, pix=False):
        valor = validar_valor(valor)
        data = self._validar_data(data)

        # A validação acontece antes da alteração do saldo.
        novo_saldo = round(self._saldo + valor, 2)

        tipo = 'PIX_RECEBIDO' if pix else 'DEPOSITO'

        self.add_extrato(tipo, valor, data)
        self._saldo = novo_saldo

    def add_extrato(self, tipo, valor, data):
        if not isinstance(tipo, str) or not tipo.strip():
            raise ValueError("O tipo da transação deve ser informado.")

        data = self._validar_data(data)
        valor = validar_valor(valor, "valor da transação", permitir_zero=True)

        self._extrato.append({
            'tipo': tipo.strip(),
            'valor': valor,
            'data': data
        })

    def ja_lancado_no_mes(self, tipo, data):
        data = self._validar_data(data)

        if len(data) < 7:
            raise ValueError("A data informada não possui um formato válido.")

        mes = data[:7]

        return any(
            t.get('tipo') == tipo and str(t.get('data', ''))[:7] == mes
            for t in self._extrato
            if isinstance(t, dict)
        )


class ContaCorrente(Conta):
    relacao_chaves_pix = {}

    def __init__(self, saldo, cliente, agencia, limite_cheque_especial,
                 tarifa_mensal, chaves_pix=None, numero=None, extrato=None):

        # Verifica os valores antes de criar a conta.
        limite_cheque_especial = validar_valor(
            limite_cheque_especial,
            "limite do cheque especial",
            permitir_zero=True
        )

        tarifa_mensal = validar_valor(
            tarifa_mensal,
            "tarifa mensal",
            permitir_zero=True
        )

        super().__init__(saldo, cliente, agencia, numero=numero, extrato=extrato)

        self.__limite_cheque_especial = limite_cheque_especial
        self.__tarifa_mensal = tarifa_mensal
        self.__chaves_pix = []

        if chaves_pix is not None:
            if not isinstance(chaves_pix, list):
                raise TypeError("As chaves PIX devem ser informadas em uma lista.")

            try:
                for pix in chaves_pix:
                    # Reaproveita a validação de duplicidade ao carregar as chaves do JSON.
                    if not self.cadastrarChavePix(pix):
                        raise ValueError("Existe uma chave PIX inválida ou duplicada.")

            except Exception:
                self.removerTodasChavesPix()
                raise

    def sacar(self, valor, data):
        valor = validar_valor(valor)
        data = self._validar_data(data)

        # Se o valor for maior que o saldo e o limite do cheque especial, o saque é recusado.
        if valor > self._saldo + self.__limite_cheque_especial:
            return False

        novo_saldo = round(self._saldo - valor, 2)

        # O limite fica fixo e o saldo pode ficar negativo até o limite contratado.
        self.add_extrato('SAQUE', valor, data)
        self._saldo = novo_saldo

        return True

    def cobrarTarifaMensal(self, data):
        data = self._validar_data(data)

        # Não deixa cobrar a tarifa duas vezes no mesmo mês.
        if self.ja_lancado_no_mes('PAGAMENTO', data):
            raise ValueError("A tarifa deste mês já foi cobrada.")

        if self.__tarifa_mensal > self._saldo + self.__limite_cheque_especial:
            raise ValueError("Saldo insuficiente.")

        novo_saldo = round(self._saldo - self.__tarifa_mensal, 2)

        self.add_extrato('PAGAMENTO', self.__tarifa_mensal, data)
        self._saldo = novo_saldo

    def cadastrarChavePix(self, chave):
        if not isinstance(chave, str) or not chave.strip():
            raise ValueError("A chave PIX deve ser informada.")

        chave = chave.strip()
        alvo = normalizar_chave(chave)

        if not alvo:
            return False

        for existente in ContaCorrente.relacao_chaves_pix:
            if normalizar_chave(existente) == alvo:
                return False

        self.__chaves_pix.append(chave)
        ContaCorrente.relacao_chaves_pix[chave] = self

        return True

    # Remove do sistema todas as chaves PIX dessa conta.
    def removerTodasChavesPix(self):
        for chave in [
            k for k, v in ContaCorrente.relacao_chaves_pix.items()
            if v is self
        ]:
            del ContaCorrente.relacao_chaves_pix[chave]

        self.__chaves_pix = []

    @staticmethod
    def achar_conta_por_pix(chave):
        # Devolve a conta dona da chave PIX, ou None se a chave não existir.
        if not isinstance(chave, str) or not chave.strip():
            return None

        chave = chave.strip()
        conta = ContaCorrente.relacao_chaves_pix.get(chave)

        if conta is not None:
            return conta

        alvo = normalizar_chave(chave)

        if not alvo:
            return None

        achadas = {}

        for chave_cadastrada, conta_cadastrada in ContaCorrente.relacao_chaves_pix.items():
            if normalizar_chave(chave_cadastrada) == alvo:
                achadas[conta_cadastrada.numero] = conta_cadastrada

        if len(achadas) > 1:
            raise ValueError(
                "Mais de uma conta combina com essa chave. "
                "Digite a chave completa, com pontos, traços e parênteses."
            )

        return next(iter(achadas.values()), None)

    def transferenciaPix(self, valor, data, chave):
        valor = validar_valor(valor)
        data = self._validar_data(data)

        try:
            conta_receptor = self.achar_conta_por_pix(chave)
        except ValueError as erro:
            return False, str(erro)

        if conta_receptor is None:
            return False, "Chave pix inexistente."

        if conta_receptor is self:
            return False, "Impossível transferir para a mesma conta."

        # Guarda os dados dos dois lados para garantir que a transferência seja atômica.
        saldo_pagador = self._saldo
        saldo_receptor = conta_receptor.saldo
        extrato_pagador = self.emitirExtrato()
        extrato_receptor = conta_receptor.emitirExtrato()

        try:
            if not self.sacar(valor, data):
                return False, "Saldo insuficiente."

            # O destinatário recebe o valor somente depois que o saque é realizado.
            conta_receptor.depositar(valor, data, pix=True)

            # Identifica a saída como PIX no extrato do pagador.
            self._extrato[-1]['tipo'] = 'PIX_ENVIADO'

        except Exception:
            # Se qualquer etapa falhar, os dois lados voltam ao estado anterior.
            self._saldo = saldo_pagador
            self._extrato = extrato_pagador

            conta_receptor._saldo = saldo_receptor
            conta_receptor._extrato = extrato_receptor

            return False, "Não foi possível concluir a transferência."

        return True, "Sucesso."

    def to_dict(self, tipo_escrito_bonitinho=False):
        return {
            "tipo": "Corrente" if tipo_escrito_bonitinho else "ContaCorrente",
            "numero": str(self.numero),
            "saldo": self.saldo,
            "agencia": self.agencia,
            "limiteChequeEspecial": self.limite_cheque_especial,
            "tarifaMensal": self.tarifa_mensal,
            "chavesPix": self.__chaves_pix.copy(),
            "transacoes": self.emitirExtrato()
        }

    def retornarTipo(self):
        return 'Corrente'

    @property
    def limite_cheque_especial(self):
        return self.__limite_cheque_especial

    @property
    def tarifa_mensal(self):
        return self.__tarifa_mensal

    @property
    def chaves_pix(self):
        return self.__chaves_pix.copy()


class ContaPoupanca(Conta):
    def __init__(self, saldo, cliente, agencia, taxa_rendimento, numero=None, extrato=None):
        taxa_rendimento = validar_valor(
            taxa_rendimento,
            "taxa de rendimento",
            permitir_zero=True
        )

        super().__init__(saldo, cliente, agencia, numero=numero, extrato=extrato)

        self.__taxa_rendimento = taxa_rendimento

    def sacar(self, valor, data):
        valor = validar_valor(valor)
        data = self._validar_data(data)

        if valor > self._saldo:
            return False

        novo_saldo = round(self._saldo - valor, 2)

        self.add_extrato('SAQUE', valor, data)
        self._saldo = novo_saldo

        return True

    def aplicarRendimento(self, data):
        data = self._validar_data(data)

        # Não deixa aplicar o rendimento duas vezes no mesmo mês.
        if self.ja_lancado_no_mes('RENDIMENTO', data):
            raise ValueError("O rendimento deste mês já foi aplicado.")

        rendimento = validar_valor(
            self._saldo * self.__taxa_rendimento,
            "rendimento",
            permitir_zero=True
        )

        novo_saldo = round(self._saldo + rendimento, 2)

        self.add_extrato("RENDIMENTO", rendimento, data)
        self._saldo = novo_saldo

    def resgateTotal(self, data):
        data = self._validar_data(data)
        saldo = self._saldo

        if saldo <= 0:
            raise ValueError("Não há saldo para resgatar.")

        if not self.sacar(saldo, data):
            raise ValueError("Não foi possível realizar o resgate.")

        return saldo

    def consultar_projecao(self, meses):
        if isinstance(meses, bool) or not isinstance(meses, int):
            raise TypeError("A quantidade de meses deve ser um número inteiro.")

        if meses < 0:
            raise ValueError("A quantidade de meses não pode ser negativa.")

        try:
            resultado = self._saldo * ((1 + self.__taxa_rendimento) ** meses)
        except OverflowError:
            raise ValueError("A projeção ultrapassou o limite numérico permitido.")

        return validar_valor(resultado, "projeção", permitir_zero=True)

    def retornarTipo(self):
        return 'Poupança'

    def to_dict(self, tipo_escrito_bonitinho=False):
        return {
            "tipo": "Poupança" if tipo_escrito_bonitinho else "ContaPoupanca",
            "numero": str(self.numero),
            "saldo": self.saldo,
            "agencia": self.agencia,
            "taxaRendimento": self.taxa_rendimento,
            "transacoes": self.emitirExtrato()
        }

    @property
    def taxa_rendimento(self):
        return self.__taxa_rendimento
