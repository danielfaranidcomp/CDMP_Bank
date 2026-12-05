cpf = "05856430590"

cpf = list(cpf)
for i in [3, 7, 11]:
    cpf.insert(i, '-' if i == 11 else '.')
print("".join(cpf))


# ((3, 7), .)
# 11, -