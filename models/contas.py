import re
from abc import ABC, abstractmethod


def normalizar_chave(chave):
    """Padroniza uma chave pix para comparação, ignorando diferenças de digitação:
    espaços nas pontas, maiúsculas em e-mail e pontuação em CPF/telefone."""
    texto = str(chave).strip()
    if '@' in texto:
        return texto.lower()
    # só dígitos e símbolos de CPF/telefone -> compara apenas os números
    if re.fullmatch(r'[\d\s().+\-]+', texto):
        digitos = re.sub(r'\D', '', texto)
        # telefone digitado com código do país (+55)
        if len(digitos) == 13 and digitos.startswith('55'):
            digitos = digitos[2:]
        return digitos
    return texto.lower()

class Conta(ABC):
    _ultimo_numero = 10000

    def __init__(self, saldo, cliente, agencia, extrato=None, numero=None):
        if numero:
            self._numero = numero
            base = int(numero.split('-')[0])
            if base > Conta._ultimo_numero:
                Conta._ultimo_numero = base
        else:
            Conta._ultimo_numero += 1
            self._numero = f'{Conta._ultimo_numero}-{Conta._ultimo_numero % 9}'

        self._cliente = cliente
        self._saldo = saldo
        self._agencia = agencia
        self._extrato = list(extrato) if extrato else []

    @abstractmethod
    def sacar(self, valor):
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
        return self._extrato.copy()

    def depositar(self, valor, data, pix=False):
        if valor <= 0:
            raise ValueError("Erro! O valor deve ser maior que zero")
        self._saldo += valor
        if pix:
            self.add_extrato('PIX_RECEBIDO', valor, data)
        else:
            self.add_extrato('DEPOSITO', valor, data)

    def add_extrato(self, tipo, valor, data):
        self._extrato.append({'tipo': tipo, 'valor': valor, 'data': data})


class ContaCorrente(Conta):
    relacao_chaves_pix = {}

    def __init__(self, saldo, cliente, agencia, limite_cheque_especial, 
                 tarifa_mensal, chaves_pix=None, numero=None, extrato=None):
        super().__init__(saldo, cliente, agencia, numero=numero, extrato=extrato)
        self.__limite_cheque_especial = limite_cheque_especial
        self.__tarifa_mensal = tarifa_mensal
        if chaves_pix:
            self.__chaves_pix = list(chaves_pix)
            for pix in chaves_pix:
                ContaCorrente.relacao_chaves_pix[pix] = self
        else:
            self.__chaves_pix = []

    def sacar(self, valor, data, pix=False):
        # se o valor for negativo ou zero:
        if valor <= 0:
            return False
        # se o valor for maior que o cheque especial e o saldo, dá erro
        if valor > self._saldo + self.__limite_cheque_especial:
           return False
        # aqui é pra valores maiores que o saldo mas que o cheque especial cobre
        if valor > self._saldo:
            self.__limite_cheque_especial -= valor - self._saldo 
            self._saldo = 0
        else:
            # último caso, valor menor que saldo
            self._saldo -= valor

        # diferentes aparições no extrato caso seja pix ou saque
        if pix:
            self.add_extrato('PIX_ENVIADO', valor, data)
        else:
            self.add_extrato('SAQUE', valor, data)
        return True

    def cobrarTarifaMensal(self, data):
        if self.__tarifa_mensal > self._saldo:
            raise ValueError(f"Erro: Saldo insuficiente.")
        self._saldo -= self.__tarifa_mensal
        self.add_extrato('PAGAMENTO', self.__tarifa_mensal, data)

    def cadastrarChavePix(self, chave):
        if chave and chave not in self.__chaves_pix:
            self.__chaves_pix.append(chave)
            ContaCorrente.relacao_chaves_pix[chave] = self
            return True
        return False

    @staticmethod
    def achar_conta_por_pix(chave):
        # devolve a conta dona da chave pix, ou None se a chave não existir.
        # Aceita a chave exatamente como cadastrada ou digitada de outro jeito
        # (CPF sem pontos, telefone com +55, e-mail em maiúsculas, espaços...).
        chave = str(chave).strip()
        conta = ContaCorrente.relacao_chaves_pix.get(chave)
        if conta:
            return conta
        alvo = normalizar_chave(chave)
        if not alvo:
            return None
        achadas = {}
        for chave_cadastrada, conta_cadastrada in ContaCorrente.relacao_chaves_pix.items():
            if normalizar_chave(chave_cadastrada) == alvo:
                achadas[conta_cadastrada.numero] = conta_cadastrada
        if len(achadas) > 1:
            raise ValueError("Mais de uma conta combina com essa chave. "
                             "Digite a chave completa, com pontos, traços e parênteses.")
        return next(iter(achadas.values()), None)

    def transferenciaPix(self, valor, data, chave):
        try:
            conta_receptor = self.achar_conta_por_pix(chave)
        except ValueError as erro:
            return False, str(erro)
        if conta_receptor is self:
            return False, "Impossível transferir para a mesma conta"
        # verifica se a chave pix existe
        if not conta_receptor:
            return False, "Chave pix inexistente."
        # verifica se é possível o saque e já faz ele
        if self.sacar(valor, data, pix=True):
            conta_receptor.depositar(valor, data, pix=True) # e tome o pix
            return True, "Sucesso"
        return False, "Saldo insuficiente"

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


class ContaPoupanca(Conta):
    def __init__(self, saldo, cliente, agencia, taxa_rendimento, numero=None, extrato=None):
        super().__init__(saldo, cliente, agencia, numero=numero, extrato=extrato)
        self.__taxa_rendimento = taxa_rendimento

    def sacar(self, valor, data):
        if valor <= 0:
            return False
        if valor > self._saldo:
            return False
        self._saldo -= valor
        self.add_extrato('SAQUE', valor, data)
        return True

    def aplicarRendimento(self, data):
        rendimento = self._saldo * self.__taxa_rendimento
        self._saldo += rendimento
        self.add_extrato("RENDIMENTO", rendimento, data)

    def resgateTotal(self):
        saldo = self._saldo
        self.sacar(saldo)
        return saldo

    def consultar_projecao(self, meses):
        return self._saldo * ((1 + self.__taxa_rendimento) ** meses)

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