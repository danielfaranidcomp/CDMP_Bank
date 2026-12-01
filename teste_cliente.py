import json
from types import SimpleNamespace
from models.clientes import Cliente

with open("dados_bancarios.json", encoding="utf-8-sig") as f:
    agencias = json.load(f)

clientes = []
for ag in agencias:
    for c in ag["clientes"]:
        contas = [SimpleNamespace(**x) for x in c["contas"]]
        clientes.append(Cliente(c["nome"], c["cpf"], c["telefone"], c["email"], contas))

assert len(clientes) == 2200
assert sum(len(c.getContas()) for c in clientes) == 2927
print("OK carga:", len(clientes), "clientes")

c0 = clientes[0]
assert (c0.nome, c0.cpf) == ("Fernanda Almeida Fernandes", "100.000.016-86")
assert [x.numero for x in c0.getContas()] == ["10020-3", "10021-4"]
print("OK dados:", c0.nome, c0.cpf)

nova = SimpleNamespace(numero="99999-9", saldo=0.0)
c0.adicionarConta(nova)
c0.adicionarConta(nova)
assert len(c0.getContas()) == 3
print("OK adicionarConta")

c0.removerConta("99999-9")
assert len(c0.getContas()) == 2
print("OK removerConta")

c0.atualizarCadastro(telefone="(11) 90000-0000")
assert c0.telefone == "(11) 90000-0000"
assert c0.cpf == "100.000.016-86"
print("OK atualizarCadastro")

print("Todos os testes passaram.")