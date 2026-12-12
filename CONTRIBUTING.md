# Contribuer à OpenRoom

Merci de votre intérêt ! Les issues et PR sont bienvenues en français ou en anglais.

## Mise en route

```bash
npm install
npm run check   # typecheck + tests, doit passer avant toute PR
npm run dev     # agent simulé sur http://127.0.0.1:8080
```

## Règles

- **Pas de dépendance d'exécution** dans `apps/agent` et `packages/*` sans discussion préalable dans une issue.
- TypeScript « effaçable » uniquement (pas d'`enum`, pas de propriétés de paramètres) : Node.js exécute
  le code directement.
- Toute nouvelle fonctionnalité arrive avec ses tests. Un correctif de bug arrive avec un test qui échouait avant.
- Ne présentez jamais une fonctionnalité comme testée sur matériel si elle ne l'a été qu'en simulation :
  utilisez 🧪 dans la doc.
- Messages de commit en anglais, au format [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat(connectors): add Whereby`).

## Ajouter une plateforme

1. Un connecteur dans `packages/connectors/src/index.ts` (reconnaissance + URL de connexion) et ses tests.
2. Ses raccourcis micro/caméra dans `apps/agent/src/drivers/chromium.ts`.
3. Une ligne dans le tableau du README.

## Certificat d'origine (DCO)

Chaque commit doit être signé (`git commit -s`), ce qui atteste que vous avez le droit de soumettre
ce code sous licence Apache-2.0 ([developercertificate.org](https://developercertificate.org/)).
