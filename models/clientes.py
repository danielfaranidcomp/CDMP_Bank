class Cliente:
    registros = {}

    def __init__(self, nome, cpf, telefone, email, contas=None):
        self._nome = nome
        self._cpf = cpf
        self._telefone = telefone
        self._email = email
        self._contas = list(contas) if contas else []
        Cliente.registros[cpf] = self

    @property
    def nome(self):
        return self._nome

    @property
    def cpf(self):
        return self._cpf

    @property
    def telefone(self):
        return self._telefone

    @property
    def email(self):
        return self._email

    def atualizarCadastro(self, nome=None, telefone=None, email=None):
        if nome is not None:
            self._nome = nome
        if telefone is not None:
            self._telefone = telefone
        if email is not None:
            self._email = email

    def adicionarConta(self, conta):
        if any(c.numero == conta.numero for c in self._contas):
            return
        self._contas.append(conta)

    def removerConta(self, numeroConta):
        self._contas = [c for c in self._contas if c.numero != numeroConta]

    def getContas(self):
        return list(self._contas)

    def excluirRegistro(self):
        Cliente.registros.pop(self._cpf, None)

    def to_dict(self):
        lista_contas = [conta.to_dict() for conta in self.getContas()]
        return {
            "nome": self.nome,
            "cpf": self.cpf,
            "telefone": self.telefone,
            "email": self.email,
            "contas": lista_contas
        }