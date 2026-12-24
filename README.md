# Cotator

Aplicativo para quem vende no Mercado Livre cuidar dos **próprios anúncios**: preço, estoque, histórico de preços e competição no catálogo.

**[Abrir a demonstração](https://xbetex.github.io/cotator/)**. Ela funciona no navegador, sem login e com dados fictícios.

> **Status:** o aplicativo está implementado e testado contra uma API simulada. O uso com uma conta real depende da aprovação no DevCenter do Mercado Livre.

## O que faz

- Lista os anúncios da conta conectada, com busca e filtros
- Altera preço e estoque, pausa e reativa anúncios
- Mostra se o anúncio está ganhando ou perdendo no catálogo e o preço para ganhar
- Guarda o histórico dos preços do vendedor e compara o preço atual com a média
- Impede, no Cotator, preços abaixo do mínimo definido pelo vendedor
- Avisa sobre estoque baixo ou zerado

Preço e estoque de anúncios com variações são somente leitura no Cotator.

## Como usar

Requer Python 3.10 ou mais recente, sem outras dependências.

1. Copie `.env.example` para `.env` e preencha com os dados do aplicativo no DevCenter.
2. Execute `python -m cotator`.
3. Clique em **Conectar conta**, autorize no Mercado Livre e depois em **Sincronizar anúncios**.

Testes: `python -m unittest discover -s tests`

## Uso da API do Mercado Livre

| Permissão | Acesso | Motivo |
|---|---|---|
| Usuários | Padrão da plataforma | Identificar a conta conectada |
| Publicação e sincronização | Leitura e escrita | Ler anúncios, preços e competição; alterar preço, estoque e situação |

Recursos usados: `/users/me`, `/users/{id}/items/search`, `/items`, `/items/{id}/prices` e `/items/{id}/price_to_win`.

O Cotator **não** cria nem exclui anúncios, não acessa vendas ou mensagens, não faz compras e não coleta páginas do site por scraping. Alterações só são enviadas por ação do vendedor.

## Privacidade e segurança

- Login por OAuth 2.0 com PKCE e `state` de uso único. O Cotator nunca vê a senha.
- O servidor atende somente o próprio computador (`127.0.0.1`).
- Tokens, histórico e credenciais ficam no computador do vendedor, fora do repositório, em arquivos sem criptografia própria.
- A [página de retorno](docs/callback.html) só repassa o código temporário de autorização ao Cotator local.
- **Desconectar** apaga o token e os dados locais. A permissão também pode ser revogada na conta do Mercado Livre.

## Aviso

Projeto independente, sem vínculo, patrocínio ou endosso do Mercado Livre. As marcas citadas pertencem aos seus respectivos donos.
