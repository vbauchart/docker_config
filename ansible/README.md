# Automatisation Ansible – Déploiement Hôte Debian Vanilla

Ce répertoire Ansible permet de provisionner et configurer l'ensemble des composants nécessaires **hors Docker** pour installer ou réinstaller entièrement le serveur sur une distribution Debian Vanilla.

---

## 📦 Ce que gère Ansible (hors conteneurs)

1. **`common`** :
   - Mise à jour du système et installation des paquets essentiels (`curl`, `git`, `htop`, `moreutils`, `sudo`, etc.).
   - Création de l'arborescence des répertoires de données (`/srv/docker_config`, `/home/vincent/docker/*`, etc.).
   - Sécurisation des permissions sur le répertoire de sauvegardes (`0700`).

2. **`docker`** :
   - Ajout du dépôt officiel Docker CE pour Debian (clé GPG officielle).
   - Installation de Docker CE, `containerd`, `docker-compose-plugin` (v2 natif).
   - Démarrage du démon Docker et ajout de l'utilisateur au groupe `docker`.

3. **`node_exporter`** :
   - Installation du paquet natif Debian `prometheus-node-exporter` (exécuté via systemd sous l'utilisateur isolé `prometheus`).
   - Configuration de l'écoute sur l'IP passerelle Docker (`172.17.0.1:9100`) : cela permet à Prometheus de collecter toutes les métriques de la machine hôte **sans** avoir besoin d'un conteneur avec `pid: host` ni de monter la racine `/`.

4. **`fail2ban`** :
   - Installation et configuration de Fail2ban pour protéger SSH et les accès exposés.
   - Initialisation du socket `/var/run/fail2ban/fail2ban.sock` exploité par l'exportateur Prometheus.

5. **`backup`** :
   - Installation de `restic`.
   - Configuration de la tâche Cron quotidienne pour l'exécution automatique de `backup_full.sh`.

---

## 🚀 Utilisation (Directement sur le serveur)

L'inventaire `inventory.ini` est configuré par défaut pour une exécution locale directe (`localhost` avec `ansible_connection=local`).

Puisque `ansible-community` (v12) est installé sur le serveur :
```bash
cd /srv/docker_config/ansible
ansible-playbook site.yml
```
*(ou si votre utilisateur nécessite la saisie du mot de passe `sudo` : `ansible-playbook site.yml --ask-become-pass`)*

### Exécuter un rôle spécifique (Tags)

```bash
# Uniquement installer et configurer node_exporter natif :
ansible-playbook site.yml --tags node_exporter

# Uniquement le rôle Docker :
ansible-playbook site.yml --tags docker

# Uniquement les sauvegardes Restic :
ansible-playbook site.yml --tags backup
```

### Mode simulation (Dry-run)

Pour simuler l'exécution sans appliquer aucune modification sur la machine et prévisualiser le diff :
```bash
ansible-playbook site.yml --check --diff
```
*(L'option `--check` simule les tâches, et `--diff` affiche précisément les lignes de configuration modifiées).*

---

## 🔄 Conséquence sur `docker-compose.yaml`

Une fois ce playbook exécuté :
1. Le service `node_exporter` dans `docker-compose.yaml` peut être supprimé.
2. Dans `prometheus/prometheus.yml`, la cible `node_exporter:9100` est remplacée par :
   ```yaml
   - job_name: kimsufi
     static_configs:
       - targets: ['172.17.0.1:9100']
   ```
   *(172.17.0.1 étant l'IP de la passerelle de l'hôte vue depuis les conteneurs Docker).*
