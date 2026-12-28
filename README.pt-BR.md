# brokenpage

*[Read in English](README.md)*

**Seu scraper passa nos testes. Ele perceberia se a página mudasse?**

Scraper que quebra é fácil de consertar. O caro é o que continua rodando e devolve o preço errado, ou uma linha a
menos. O `brokenpage` recebe uma página que você salvou e o seu parser, estraga a página de todas as pequenas formas
que conhece, uma de cada vez, e mostra cada dano que gerou **dado errado e nenhum erro**.

## Exemplo

[`examples/fines.py`](examples/fines.py) tem dois leitores da mesma página de multas. Os dois passam num teste comum.

```python
def test_careless(brokenpage):
    brokenpage(careless, PAGE)
```

```
careless: 60 damaged pages, 0 refused, 28 read as before, 32 silent errors

[structure] remove <tr.fine> at /html/body/table/tr[1]
    expected: {'A1': '10.00'}
    got:      {}
    and 3 more with this result
```

*(1 dos 11 resultados errados que ele lista.)* O outro leitor compara o que leu com o número de multas e com o total
que a página anuncia, e lança uma exceção quando não batem:

```
careful: 60 damaged pages, 43 refused, 17 read as before, 0 silent errors
```

## Uso

Python 3.11 ou mais novo.

```bash
pip install brokenpage
```

Com pytest, use a fixture `brokenpage`. O teste falha se houver algum erro silencioso, e as contagens aparecem no fim.

```python
def test_reader(brokenpage):
    page = Path("tests/pages/product.html").read_text("utf-8")
    brokenpage(read_product, page, refuse=LayoutChanged)
```

Sem pytest, `check` recebe os mesmos argumentos e devolve um relatório.

| Argumento | Para que serve |
|---|---|
| `refuse` | O que o seu parser lança quando não confia na página. Qualquer outra exceção passa adiante, para que uma quebra não seja confundida com uma recusa. O padrão aceita qualquer exceção. |
| `facts` | Transforma o resultado no que não pode mudar, por exemplo para ignorar a ordem. Uma exceção nela é um erro silencioso, a não ser que você defina `refuse`. |
| `accept` | Devolve `True` para um erro silencioso conhecido e aceito. Ele é contado à parte, não escondido. |
| `empty_ok` | Para uma página que diz que não há resultados. |
| `limit` | No máximo este número de páginas por tipo de dano. O relatório diz quantas ficaram de fora. |
| `damages` | Quais danos usar. Dá para somar uma função sua, que gera `(rótulo, página estragada)`. |

`pytest --brokenpage-limit 200` define o limite para uma execução rápida.

## Limites

- Um erro silencioso nem sempre é um bug do parser. Se a página mostra algo num lugar só, nada nela prova que aquilo
  sumiu. O relatório mostra onde isso acontece; aceitar ou não é decisão sua.
- Ele testa uma página salva. Não avisa que o site mudou hoje.
- Zero erros silenciosos quer dizer que nenhum destes danos passou despercebido, não que nenhuma mudança passará.
- Ele não troca dois valores de lugar, não estraga atributos um a um e não lê JSON escrito como texto dentro de um
  script.
- Ele não estraga feeds XML, como RSS; recusa com uma mensagem.
- O parser roda uma vez para cada página estragada. Parser lento ou página grande pede `limit`.

Os tipos de dano e a origem do projeto estão no [README em inglês](README.md). Licença MIT.
