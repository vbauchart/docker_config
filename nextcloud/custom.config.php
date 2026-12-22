<?php

$CONFIG = array (
  // ----------------------------------------------------------------------
  // 1. Réseau & Reverse Proxy Traefik
  // ----------------------------------------------------------------------
  'trusted_proxies' => array (
    0 => '10.0.0.0/8',
    1 => '172.16.0.0/12',
    2 => '192.168.0.0/16',
  ),
  'overwriteprotocol'     => 'https',
  'forwarded_for_headers' => array('HTTP_X_FORWARDED_FOR'),

  // ----------------------------------------------------------------------
  // 2. Cache & Verrouillage distribué (Redis + APCu)
  // ----------------------------------------------------------------------
  'memcache.local'       => '\\OC\\Memcache\\APCu',
  'memcache.distributed' => '\\OC\\Memcache\\Redis',
  'memcache.locking'     => '\\OC\\Memcache\\Redis',
  'redis' => array (
    'host'    => 'redis',
    'port'    => 6379,
    'timeout' => 1.5,
  ),

  // ----------------------------------------------------------------------
  // 3. Stockage & Répertoires
  // ----------------------------------------------------------------------
  'datadirectory' => '/data',

  // ----------------------------------------------------------------------
  // 4. Paramètres de messagerie (les identifiants restent dans config.php)
  // ----------------------------------------------------------------------
  'mail_smtpsecure'   => 'ssl',
  'mail_sendmailmode' => 'smtp',
  'mail_smtpauth'     => 1,

  // ----------------------------------------------------------------------
  // 5. Sécurité & Paramètres système
  // ----------------------------------------------------------------------
  'twofactor_enforced'                 => 'true',
  'twofactor_enforced_groups'          => array (0 => 'admin'),
  'twofactor_enforced_excluded_groups' => array (),
  'default_phone_region'              => 'FR',
  'maintenance_window_start'          => 1, // Exécute les tâches lourdes entre 01h et 05h UTC
  'log_type'                          => 'errorlog',
  'loglevel'                          => 2, // WARN (niveau recommandé en production)
);
