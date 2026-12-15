# Precificador incorporado à plataforma

Fonte: programa `app.py` de **Precificador de Produtos**, capturado em 20/10/2026.
Os arquivos originais e dados iniciais estão em `preservado`, com hashes em
`preservado/manifesto_precificador.json` (somente local).

Imports locais foram qualificados. Os repositórios receberam caminhos opcionais
explícitos; `MainWindow` aceita o repositório de histórico por injeção. As conexões
de histórico usam `contextmanager`/`closing` e conexão SQLite padrão, conservando
transações, fechamento e o autorizador de segurança da plataforma.

O adaptador `plataforma_admin/pricing_module.py` centraliza aparência e destinos
de exportação. A navegação foi adaptada em `module_layout.py`. Os cálculos e as
regras de importação continuam nos serviços copiados do programa principal.

`xlsxwriter/` contém XlsxWriter 3.2.9, já distribuído no programa original, com
imports qualificados para este pacote. Não há inclusão de pastas originais no
`sys.path` nem instalação necessária durante o uso. A licença BSD-2-Clause está
em `xlsxwriter/LICENSE.txt`; fonte oficial:
https://github.com/jmcnamara/XlsxWriter/tree/RELEASE_3.2.9.

`ferramentas/testes_precificador/` conserva os testes de negócio do original,
com imports qualificados, e uma NF-e sintética. Os testes integrados da janela
estão em `ferramentas/validar_precificador.py`.
