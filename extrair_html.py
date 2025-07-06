import json

# Ler o arquivo JSON
with open('historico-html/resposta-backend.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Extrair o HTML
html_content = data['html']

# Salvar como arquivo HTML
with open('historico-html/html-extraido.html', 'w', encoding='utf-8') as f:
    f.write(html_content)

print('HTML extraído e salvo em historico-html/html-extraido.html')