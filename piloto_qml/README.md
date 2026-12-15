# Piloto QML da Plataforma Administrativa

No Windows, abra **Iniciar piloto.cmd**. O piloto usa o PySide6 6.11 do ambiente `.venv` da Plataforma. Para preparar esse ambiente pelo repositório, siga a seção de instalação do README principal.

O HUB inclui os oito módulos, busca por nome e descrição, três atalhos para filas e abas que podem ser alternadas, fechadas e reabertas. Cada destino abre uma prévia de leitura com registros fictícios. A Consulta CMED permite testar a pesquisa da amostra por nome e código. O botão de atualização no HUB relê a amostra em segundo plano.

- Use **Ctrl+F** para focar a busca e **Enter** na busca do HUB para abrir o primeiro resultado.
- Use **Ctrl+Tab** ou **Ctrl+Shift+Tab** para alternar abas, **Ctrl+W** para fechar, **Ctrl+Shift+T** para reabrir e **Ctrl+Home** para voltar ao HUB.
- Reduza a janela e alterne o tema e a barra lateral para avaliar a adaptação da interface.

A amostra fica em `demonstracao.json`. O piloto lê apenas essa amostra. Preferências, logs e arquivos temporários ficam em `execucao/`, pasta local ignorada pelo Git. Temas e estado da barra lateral são guardados pelo piloto. A sessão de avaliação começa no HUB a cada abertura.

Para executar pelo terminal a partir da raiz do projeto:

```powershell
& .\.venv\Scripts\python.exe -B .\piloto_qml\piloto.py
```
