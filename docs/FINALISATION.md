# Finalisation — état vérifié et blocages (2026-12-06)

## État après fusion — 12 décembre 2026

Les PR #38 à #43 ont été intégrées dans l’ordre. Le commit vérifié en CI est `054128d71f9f3874edaf55ed25e7280edc3993cb`. La [CI finale](https://github.com/takatakca/C4PCUT/actions/runs/49016716823) a réussi. Python, 128 réussis et deux ignorés selon les capacités de l’hôte. Node 23/23. Docker privé, Chromium et encodage isolé réussis. Les six CI après fusion ont réussi leurs 12 tâches.

L’accès au VPS privé reste le point bloquant. Les notes ne donnent ni hôte ni identifiant d’application Coolify C4PCUT. Le service doit rester sur le port 8765 en boucle locale, via un tunnel SSH autorisé. Aucune mise en service ni preuve LIVE obtenue. Voir le [bilan de fusion](https://github.com/takatakca/C4PCUT/pull/43#issuecomment-7658440771) et la [procédure VPS](DEPLOYMENT.md). Les sections suivantes conservent l’historique antérieur aux fusions.

Ordre de Matt du 2026-12-06 : finaliser, tout LIVE et fonctionnel, rapporter seulement du vérifié. Ce document sépare ce qui a été **vérifié en exécution réelle** de ce qui **ne peut pas être terminé sans le propriétaire**.

## 1. Blocage de fusion de la PR #36 — résolu

- **Ce qui bloquait :** ni GitHub ni le dépôt. `main` n'a aucune protection de branche ni ruleset, la PR était fusionnable et la CI était verte (run 47605162306 sur 586dbab). Le refus venait du garde-fou automatique de la session de l'agent, qui n'autorise pas l'agent à fusionner seul dans `main`.
- **Résolution :** le propriétaire (`takatakca`) a fusionné la PR #36 le 2026-12-06 à 13:14 UTC → `main` @ cc362f3d.
- **CI de `main` @ cc362f3d :** run 47653832996, succès (Python, Node, Docker privé, Chromium).
- **Pour la suite :** toute PR de l'agent demande une fusion manuelle par le propriétaire, ou une autorisation explicite de fusion dans la session.

## 2. Vérifié en exécution réelle sur `main` @ cc362f3d (bac à sable de l'agent)

| Vérification | Résultat |
|---|---|
| `python -m unittest discover -s tests` (FFmpeg réel) | 91/91 OK |
| `node --test integration/test-*.mjs` | 21/21 OK |
| `integration/browser_smoke.py` dans un vrai Chrome 158 (serveur réel, espace privé restreint) : import, analyse, verrous, export FFmpeg et téléchargement, quota épuisé, sauvegarde/ouverture/suppression, multipiste audio, overlays | PASS |

Remarque : avec Playwright 1.63 local (la CI épingle 1.65.2), `to_be_disabled()` sur un `<option>` échoue alors que l'attribut `disabled` est bien présent. Avec une assertion sur l'attribut, le parcours complet passe. Ce n'est pas un défaut du produit : la CI épinglée est verte.

**Non vérifié ici :** image Docker (pas de démon Docker dans le bac à sable ; couverte par la CI), inférence Whisper/Ollama réelle (aucun modèle provisionné), performance QHD/4K.

## 3. Ce qui empêche « 100 % LIVE » — actions du propriétaire

Aucune instance C4PCUT n'est en ligne. Aucune URL de production n'existe dans le dépôt ni dans Drive (aucun document C4PCUT trouvé dans Drive le 2026-12-06).

1. **Accès au serveur.** L'agent n'a ni accès SSH au VPS, ni accès Coolify. `docs/DEPLOYMENT.md` prévoit seulement un **conteneur privé derrière tunnel SSH**, et interdit explicitement un domaine Coolify public ou un reverse proxy. → Matt : fournir l'accès, ou exécuter lui-même la procédure de `docs/DEPLOYMENT.md` (overlay owner + persistance) avec le commit cc362f3d.
2. **Approbation de mise en production publique.** Elle n'est pas donnée. Prérequis encore ouverts (voir `docs/DEPLOYMENT.md`, « Before public SaaS ») : isolation des workers (sandbox média, contrôle du trafic sortant), quotas disque, file de rendu durable, revue sécurité et charge, TLS, intégration comptes et facturation V1.
3. **Valeurs commerciales.** Les profils de plan (free/standard/pro), les quotas de rendu et la tarification annuelle (`docs/PRICING.md`) ne sont pas approuvés. L'agent ne les invente pas.
4. **Modèles IA locaux.** Whisper et Ollama doivent être provisionnés séparément par le propriétaire. Aucun téléchargement automatique.
5. **Envois externes.** Aucun envoi fait. Chaque envoi demande le oui de Matt, item par item.

Règles respectées : aucun achat, aucun envoi externe, pas de WordPress, pas de MongoDB (le projet utilise SQLite local et n'a pas de base serveur ; toute base serveur future sera PostgreSQL sur Coolify).

## 4. Mise à jour du 2026-12-09

- **État revérifié :** `main` toujours à cc362f3d (CI 47653832996 verte). La PR #37 (notes) n'a pas été fusionnée ; son contenu est inclus dans la PR du fondu enchaîné.
- **Fait et vérifié en exécution réelle (branche `feat/cross-dissolve`) :** fondu enchaîné entre scènes, sans changement de durée ni de synchronisation audio. Tests FFmpeg réels (mélange des deux scènes au milieu, 60 images exactes, chaîne mixte fondu + coupe, format carré + titre), test HTTP via la file de rendu, test d'interface dans Chrome. Suite locale : 94 tests Python, 21 tests Node, parcours Chrome complet.
- **Limites connues du fondu :** réglage global (pas par coupe) ; export normalisé à 30 i/s ; pas de fondu audio ; le moniteur montre des coupes franches (le fondu n'existe que dans le fichier exporté) ; sans marge de source, la coupe reste franche.
- **Concurrent direct :** voir `docs/COMPETITOR_CAPCUT.md`.
- **Toujours bloqué, côté propriétaire :** les cinq points de la section 3 sont inchangés. S'y ajoutent : (6) fusion manuelle des PR de l'agent (garde-fou de session) ; (7) courriel « TERMINÉ » : l'agent n'a aucun accès SMTP (voir WORKLOG) ; (8) notes Drive : aucune note C4PCUT n'existait ; note créée : https://docs.google.com/document/d/1W4oN0XI9PUWzvF4cbM8pu0MvQekQswl0Cqlu9tZL5dY . PR #38, CI 48318546171 verte sur 34ba97f6.

## 5. Mise à jour du 2026-12-11

- **État revérifié :** `main` toujours à cc362f3d. PR nº 37, 38 et 39 ouvertes, aucune fusionnée. La nº 39 (aperçu du MP4 rendu, autre fil, 2026-12-10) est basée sur la nº 38 ; CI 48663358853 verte. Revérifiée ici sur e982bb1d : 94 tests Python, 21 tests Node, parcours Chrome complet.
- **Fait et vérifié en exécution réelle (branche `feat/per-cut-transitions`, basée sur la nº 39) :** transition réglable coupe par coupe. Rendu FFmpeg réel mélangeant fondu enchaîné, voile blanc et coupe franche dans un même export (pixels vérifiés à chaque coupe, 99 images exactes), suivi de la scène sortante après réordonnancement, rendu HTTP via la file, parcours Chrome (réglage, annuler/rétablir, sauvegarde, réouverture, remise au défaut). Suite locale : 96 tests Python, 22 tests Node.
- **CI :** PR nº 40 (transitions par coupe), run 48727906526 vert sur fd742349.
- **Ordre de fusion pour Matt :** nº 38, puis nº 39, puis la PR des transitions par coupe (chaque PR est basée sur la précédente) ; fermer la nº 37. Fusionner seulement la dernière vers `main` après avoir changé sa base donne le même résultat.
- **Toujours bloqué, côté propriétaire :** inchangé (sections 3 et 4). Aucune instance en ligne : il manque l'accès SSH au VPS ou à Coolify, ou l'exécution par Matt de `docs/DEPLOYMENT.md`. Aucun courriel envoyé (consigne du 2026-12-11).

## 6. Mise à jour du 2026-12-11 (soir) — limites connues traitées

Branche `feat/known-limits`, basée sur la PR nº 40. Aucune fusion vers `main`, aucun déploiement.

- **Fondu audio (fait, vérifié) :** case « Crossfade audio on dissolves ». Sur les coupes en fondu enchaîné, le son se fond sur les mêmes marges que l'image (audio source et trame sonore). Désactivé par défaut. Test FFmpeg réel : niveaux sonores mesurés avant et après la coupe, durée et synchro inchangées, aucun effet sur les voiles et coupes franches.
- **Fondu dans le moniteur (fait, vérifié, approximatif) :** pendant la lecture de séquence, une deuxième copie muette de la source est dessinée par-dessus la scène autour de chaque coupe en fondu, avec la même règle de marges que le rendu. Limites : peut démarrer en retard le temps que la deuxième couche se positionne, n'inclut pas les effets de scène, le fondu audio n'est pas pré-écouté. Résultat exact : « Preview rendered MP4 ».
- **Isolation des processus de rendu (faite au niveau processus, vérifiée) :** `sandbox.py` confine tous les appels FFmpeg/ffprobe : environnement minimal (aucun secret du serveur transmis), pas d'entrée standard, limites de ressources (temps CPU, taille de fichier, fichiers ouverts), liste blanche de protocoles et de formats par entrée, et espace réseau vide quand le noyau l'autorise.
- **Faille corrigée par cette isolation :** sur `main` et sur les PR nº 38 à 40, un fichier importé qui est en réalité un manifeste DASH fait émettre par le serveur une requête HTTP vers une adresse choisie par l'expéditeur (SSRF), dès l'import. La liste blanche de protocoles seule ne l'arrête pas ; la liste blanche de formats l'arrête. Tests : contrôle prouvant la requête sans protection, puis zéro requête via `engine.probe`, le rendu, l'analyse musicale et le point d'entrée HTTP `/api/import`. **À fusionner avant toute exposition du service.**
- **Ce que l'isolation ne fait pas :** sous Docker par défaut, l'espace réseau vide n'est pas disponible (seccomp) ; les listes blanches et les limites s'appliquent quand même. Workers de rendu séparés, règles de sortie réseau du conteneur et quotas disque restent à faire avant un service public.
- **Vérifié localement :** 105 tests Python, 23 tests Node, parcours Chrome complet avec l'isolation active.
- **Ordre de fusion pour Matt :** 38 → 39 → 40 → PR de cette branche ; fermer la nº 37.
- **Toujours bloqué, côté propriétaire :** fusion manuelle ; accès SSH au VPS ou à Coolify (aucune instance en ligne) ; approbation de production ; plans, quotas et prix ; modèles Whisper et Ollama.

— Taktak

## 7. Reprise de la file privée — 11 décembre 2026

La branche `feat/private-render-recovery` part de la nº 41. Sur stockage persistant, les rendus en attente reprennent avec leurs réglages validés et leur réservation initiale. Un encodage interrompu reste comptabilisé. La file privée utilise le registre local existant, avec une instance par répertoire de données. L’export du projet reste accessible par « Last MP4 ». La vérification automatisée du parcours propriétaire figure dans `tests/test_private_release.py`.

La session annoncée sur la nº 41 traite les quotas disque et les règles réseau. Réconcilier les branches après revue. Le déploiement sur le VPS, la configuration de production et la fusion relèvent de Matt. Les résultats locaux et ceux de GitHub Actions couvrent les environnements de test. La certification LIVE exige encore une vérification sur l’instance privée autorisée.

## 8. Encodage principal privé et passerelle — 12 décembre 2026

La CI de la nº 42 est verte sur 5fd68f4f. La suite sur `feat/private-worker-gateway` sépare l’encodage principal dans un conteneur facultatif. Le test sur deux processus vérifie un vrai export avec pistes multiples. Les tests de passerelle et de concurrence utilisent du stockage temporaire et des identités synthétiques. Les résultats exacts de la CI figurent dans la discussion de la PR.

Le parcours privé reste le seul prévu. Réconcilier avec les travaux distincts sur les quotas disque et les règles réseau. La revue de sécurité et de capacité du serveur doit couvrir les traitements encore effectués par l’API. Matt conserve les fusions, le déploiement, les accès au serveur, les paramètres commerciaux, les modèles locaux et l’autorisation de production. L’identité et la facturation V1 en service sont hors de cette vérification.

Complément du 12 décembre — la CI 48934101005 a validé le rendu entre deux conteneurs privés. L’encodage Auto Clipper suit désormais le même chemin que l’export principal. Les tests locaux des quatre préréglages QHD et 4K sur une seconde synthétique ont produit 30 images décodées avec audio par format. Il reste à mesurer la capacité soutenue sur l’hôte de destination et à y vérifier l’isolation.
