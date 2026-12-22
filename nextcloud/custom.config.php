<?php
$CONFIG = array (
  'mail_smtpsecure'                    => 'ssl',
  'mail_sendmailmode'                  => 'smtp',
  'mail_smtpauth'                      => 1,
  'mail_smtpname'                      => getenv('NEXTCLOUD_MAIL_SMTPNAME') ?: 'vincent_bauchart',
  'mail_smtppassword'                  => getenv('NEXTCLOUD_MAIL_SMTPPASSWORD') ?: '',
  'twofactor_enforced'                 => 'true',
  'twofactor_enforced_groups'          => array (
    0 => 'admin',
  ),
  'twofactor_enforced_excluded_groups' => array (
  ),
  'log_type'                           => 'errorlog',
  'memcache.local'                     => '\\OC\\Memcache\\APCu',
);
