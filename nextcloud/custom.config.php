<?php

$hostUrl = getenv('HOST_URL') ?: 'localhost';

$CONFIG = array (
  // ----------------------------------------------------------------------
  // 1. Réseau & Reverse Proxy Traefik
  // ----------------------------------------------------------------------
  'trusted_domains' => array (
    0 => 'cloud.' . $hostUrl,
    1 => 'nextcloud',
  ),
  'trusted_proxies' => array (
    0 => '10.0.0.0/8',
    1 => '172.16.0.0/12',
    2 => '192.168.0.0/16',
  ),
  'overwrite.cli.url'     => 'https://cloud.' . $hostUrl,
  'overwriteprotocol'     => 'https',
  'forwarded_for_headers' => array('HTTP_X_FORWARDED_FOR'),

  // ----------------------------------------------------------------------
  // 2. Base de données PostgreSQL
  // ----------------------------------------------------------------------
  'dbtype'        => 'pgsql',
  'dbhost'        => getenv('NEXTCLOUD_DB_HOST') ?: 'database',
  'dbport'        => getenv('NEXTCLOUD_DB_PORT') ?: '5432',
  'dbname'        => getenv('NEXTCLOUD_DB_NAME') ?: 'nextcloud',
  'dbuser'        => getenv('NEXTCLOUD_DB_USER') ?: 'nextcloud',
  'dbpassword'    => getenv('NEXTCLOUD_DB_PASSWORD') ?: getenv('POSTGRES_PASSWORD') ?: '',
  'dbtableprefix' => 'oc_',

  // ----------------------------------------------------------------------
  // 3. Cache & Verrouillage distribué (Redis + APCu)
  // ----------------------------------------------------------------------
  'memcache.local'       => '\\OC\\Memcache\\APCu',
  'memcache.distributed' => '\\OC\\Memcache\\Redis',
  'memcache.locking'     => '\\OC\\Memcache\\Redis',
  'redis' => array (
    'host'    => getenv('NEXTCLOUD_REDIS_HOST') ?: 'redis',
    'port'    => 6379,
    'timeout' => 1.5,
  ),

  // ----------------------------------------------------------------------
  // 4. Stockage & Répertoires
  // ----------------------------------------------------------------------
  'datadirectory' => '/data',

  // ----------------------------------------------------------------------
  // 5. Messagerie SMTP
  // ----------------------------------------------------------------------
  'mail_smtpsecure'   => 'ssl',
  'mail_sendmailmode' => 'smtp',
  'mail_smtpauth'     => 1,
  'mail_smtpname'     => getenv('NEXTCLOUD_MAIL_SMTPNAME') ?: '',
  'mail_smtppassword' => getenv('NEXTCLOUD_MAIL_SMTPPASSWORD') ?: '',

  // ----------------------------------------------------------------------
  // 6. Sécurité & Paramètres système
  // ----------------------------------------------------------------------
  'twofactor_enforced'                 => 'true',
  'twofactor_enforced_groups'          => array (0 => 'admin'),
  'twofactor_enforced_excluded_groups' => array (),
  'default_phone_region'              => 'FR',
  'maintenance_window_start'          => 1, // Exécute les tâches lourdes entre 01h et 05h UTC
  'log_type'                          => 'errorlog',
  'loglevel'                          => 2, // WARN (niveau recommandé en production)
);
