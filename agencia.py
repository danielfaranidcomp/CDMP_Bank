from cliente import Cliente
class Agencia:
    def __init__(self,numero,nome,endereco):
        self.__numero=numero
        self.__nome=nome
        self.__endereco=endereco
        self.__clientes=[]
        
    def adicionandoClientes(self,cliente):
        self.__clientes.append(cliente)    
        
    def adicionandoClientesCpf(self,cpf):
        for cliente in self.cliente:
            if cliente.cpf==cpf:
                return cpf
            
    def getCliente(self):
        return list(self.__clientes)        