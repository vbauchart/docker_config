#!/usr/bin/perl
use strict;
use warnings;
use Getopt::Long;
use File::Find;
use File::Spec;
use HTTP::Tiny;
use JSON::PP;
use MIME::Base64;

# Configuration & options
my $do_delete = 0;
my $help      = 0;
my $rpc_url   = $ENV{TRANSMISSION_RPC_URL} || 'http://127.0.0.1:9091/transmission/rpc';
my $user      = $ENV{TRANSMISSION_USER}    || 'transmission';
my $downloads = $ENV{TRANSMISSION_DOWNLOAD_DIR} || '/var/lib/transmission-daemon/downloads';

GetOptions(
    'delete' => \$do_delete,
    'help|h' => \$help,
) or die "Usage: $0 [--delete]\n";

if ($help) {
    print "Usage: $0 [--delete]\n";
    print "  (sans option) : liste les fichiers orphelins (mode lecture seule)\n";
    print "  --delete      : supprime définitivement les fichiers orphelins détectés\n";
    exit 0;
}

my $password = $ENV{TRANSMISSION_PASSWORD};
if (!defined $password or $password eq '') {
    die "Erreur: variable d'environnement TRANSMISSION_PASSWORD manquante.\n";
}

# Client HTTP
my $http = HTTP::Tiny->new(timeout => 15);
my $auth_header = 'Basic ' . encode_base64("$user:$password", '');

# Étape 1 : Initialiser la session et récupérer le jeton CSRF (X-Transmission-Session-Id)
my $session_id = '';
my $test_res = $http->post($rpc_url, {
    headers => { 'Authorization' => $auth_header }
});

if ($test_res->{status} == 409) {
    $session_id = $test_res->{headers}{'x-transmission-session-id'}
        or die "Erreur: jeton X-Transmission-Session-Id absent de la réponse 409\n";
} elsif (!$test_res->{success}) {
    die "Erreur de connexion RPC à Transmission ($test_res->{status}): $test_res->{reason}\n";
}

# Étape 2 : Récupérer la liste des torrents et de leurs fichiers
my $rpc_payload = encode_json({
    method    => 'torrent-get',
    arguments => {
        fields => ['id', 'name', 'downloadDir', 'files']
    }
});

my $res = $http->post($rpc_url, {
    headers => {
        'Authorization'             => $auth_header,
        'Content-Type'              => 'application/json',
        'X-Transmission-Session-Id' => $session_id,
    },
    content => $rpc_payload,
});

if (!$res->{success}) {
    die "Erreur requête RPC torrent-get ($res->{status}): $res->{reason}\n";
}

my $data = eval { decode_json($res->{content}) };
if ($@ or !defined $data or $data->{result} ne 'success') {
    die "Réponse RPC invalide: " . ($data->{result} // $@) . "\n";
}

my $torrents = $data->{arguments}{torrents} || [];
my %known_files;

for my $t (@$torrents) {
    my $download_dir = $t->{downloadDir} // $downloads;
    $download_dir =~ s{/+$}{};

    for my $f (@{ $t->{files} || [] }) {
        my $file_name = $f->{name};
        my $full_path = File::Spec->canonpath("$download_dir/$file_name");
        $known_files{$full_path} = 1;
    }
}

print STDERR "Torrents analysés : " . scalar(@$torrents) . "\n";
print STDERR "Fichiers suivis par Transmission : " . scalar(keys %known_files) . "\n";

if (! -d $downloads) {
    die "Erreur: Répertoire de téléchargement introuvable : $downloads\n";
}

my @orphans;

find({
    wanted => sub {
        my $file = $File::Find::name;
        return unless -f $file; # Uniquement les fichiers réguliers
        my $canon = File::Spec->canonpath($file);

        if (!exists $known_files{$canon}) {
            push @orphans, $canon;
        }
    },
    no_chdir => 1,
}, $downloads);

print STDERR "Fichiers orphelins trouvés : " . scalar(@orphans) . "\n";

if (!@orphans) {
    print "Aucun fichier orphelin détecté.\n";
    exit 0;
}

for my $orphan (@orphans) {
    if ($do_delete) {
        if (unlink $orphan) {
            print "SUPPRIMÉ: $orphan\n";
        } else {
            warn "Échec suppression $orphan : $!\n";
        }
    } else {
        print "ORPHELIN: $orphan\n";
    }
}

if (!$do_delete) {
    print STDERR "\nPour supprimer ces fichiers, exécutez le script avec l'option : --delete\n";
}
