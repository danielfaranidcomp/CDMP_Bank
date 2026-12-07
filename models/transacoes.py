from datetime import date

class Transacoes():
    # deixei o parametro de data opicional, então para usos como "depositar"
    # que obrigatoriamente pegará a data atual, você pode simplesmente não 
    # colocar nada que ele ja vai colocar a data de hoje automaticamente
    def __init__(self, tipo, valor, data=None):
        self.__tipo = tipo
        self.__valor = valor
        # a data é calculada na hora da criação (e não no import do módulo)
        self.__data = str(data) if data else str(date.today())
    
    @property
    def tipo(self):
        return self.__tipo

    @property
    def valor(self):
        return self.__valor

    @property
    def data(self):
        return self.__data

    def to_dict(self):
        return {
            "tipo": str(self.tipo),
            "valor": float(self.valor),
            "data": str(self.data)
        }