from .clientes import Cliente

class Agencia():
    def __init__(self, numero, nome, endereco):
        self.__numero = numero
        self.__nome = nome
        self.__endereco = endereco
        self.__clientes = []

    def adicionarCliente(self, cliente_ou_cpf):
        if isinstance(cliente_ou_cpf, Cliente):
            self.__clientes.append(cliente_ou_cpf)
            return 
        if isinstance(cliente_ou_cpf, str):
            cliente = Cliente.registros.get(cliente_ou_cpf)
            if cliente:
                self.__clientes.append(cliente)
                return
            raise ValueError(f"Cliente de CPF {cliente_ou_cpf} não existe.")
        raise ValueError("Tipo de dado inválido.")

    def removerCliente(self, cliente_ou_cpf):
        if isinstance(cliente_ou_cpf, Cliente):
            cliente = cliente_ou_cpf
        elif isinstance(cliente_ou_cpf, str):
            cliente = Cliente.registros.get(cliente_ou_cpf)
        else:
            # ARRUMEI: antes, se mandassem um tipo estranho, a função não fazia nada e ninguém ficava sabendo
            raise ValueError("Tipo de dado inválido.")
        # ARRUMEI: antes dava erro (ValueError / remove(None)) se o cliente não estivesse na lista
        if cliente in self.__clientes:
            self.__clientes.remove(cliente)

    @property
    def clientes(self):
        return self.__clientes

    @property
    def numero(self):
        return self.__numero

    @property
    def nome(self):
        return self.__nome

    @property
    def endereco(self):
        return self.__endereco

    def to_dict(self):
        lista_clientes = [cliente.to_dict() for cliente in self.clientes]
        return {
            "numero": str(self.numero),
            "nome": str(self.nome),
            "endereco": str(self.endereco),
            "clientes": lista_clientes
        }