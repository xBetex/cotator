# Cotator

Ferramenta de uso pessoal para consultar e comparar preços de produtos do Mercado Livre, com foco em itens comprados com frequência.

> **Status:** em desenvolvimento inicial. As funcionalidades abaixo são o escopo planejado e dependem da aprovação do aplicativo no DevCenter do Mercado Livre e dos dados que a API disponibilizar.

## O problema

Quem compra os mesmos itens todo mês raramente sabe se o preço de hoje está bom. O Cotator pretende manter uma lista desses itens, registrar os preços ao longo do tempo e mostrar como o valor atual se compara ao histórico.

## Funcionalidades planejadas

- Lista de compras recorrentes, com a frequência de cada item
- Cotação avulsa para compras pontuais
- Busca de produtos no catálogo por palavra-chave ou código de barras (GTIN/EAN)
- Histórico de preços armazenado localmente
- Comparação do preço atual com o histórico

## Como vai funcionar

1. O usuário autoriza o aplicativo com a própria conta do Mercado Livre (OAuth 2.0 com PKCE).
2. O Cotator localiza os produtos da lista no catálogo, pela API oficial.
3. Os preços disponíveis são consultados e gravados em um banco de dados local.
4. O usuário vê a comparação e decide se quer comprar, diretamente no site do Mercado Livre.

## Uso da API do Mercado Livre

| Permissão | Acesso | Motivo |
|---|---|---|
| Usuários | Padrão da plataforma | Autenticação da conta |
| Publicação e sincronização | Somente leitura | Busca de produtos no catálogo |

O Cotator **não**:

- cria, altera ou exclui anúncios
- realiza compras ou pagamentos
- envia mensagens a vendedores ou compradores
- coleta páginas do site por scraping

## Privacidade e segurança

- Uso pessoal, com no máximo 10 usuários.
- Os dados ficam no computador do usuário e não são vendidos nem compartilhados com terceiros.
- Credenciais e tokens ficam fora do repositório, em arquivo local ignorado pelo Git.

## Tecnologia

Python, com armazenamento local.

## Aviso

Projeto independente, sem vínculo, patrocínio ou endosso do Mercado Livre. As marcas citadas pertencem aos seus respectivos donos.
