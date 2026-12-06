import argparse
import re
import sqlite3
import sys

from voussoirkit import pathclass
from voussoirkit import sqlhelpers
from voussoirkit import vlogging

log = vlogging.get_logger(__name__, 'database_upgrader')

upgrade_functions = []

def register(function):
    upgrade_functions.append(function)
    return function

@register
def upgrade_1_to_2(data_directory):
    '''
    In this version, the `duration` column was added to the videos table.
    '''
    log.info('Upgrading 1 to 2.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE TABLE videos_new(
        id TEXT,
        published INT,
        author_id TEXT,
        title TEXT,
        description TEXT,
        duration INT,
        thumbnail TEXT,
        download TEXT
    );
    INSERT INTO videos_new SELECT
        id,
        published,
        author_id,
        title,
        description,
        NULL,
        thumbnail,
        download
    FROM videos;
    DROP TABLE videos;
    ALTER TABLE videos_new RENAME TO videos;
    CREATE INDEX index_video_author ON videos(author_id);
    CREATE INDEX index_video_author_download ON videos(author_id, download);
    CREATE INDEX index_video_id ON videos(id);
    CREATE INDEX index_video_published ON videos(published);
    CREATE INDEX index_video_download ON videos(download);
    PRAGMA user_version = 2;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_2_to_3(data_directory):
    '''
    In this version, the `automark` column was added to the channels table, where
    you can set channels to automatically mark videos as ignored or downloaded.
    '''
    log.info('Upgrading 2 to 3.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    ALTER TABLE channels ADD COLUMN automark TEXT;
    PRAGMA user_version = 3;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_3_to_4(data_directory):
    '''
    In this version, the `views` column was added to the videos table.
    '''
    log.info('Upgrading 3 to 4.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE TABLE videos_new(
        id TEXT,
        published INT,
        author_id TEXT,
        title TEXT,
        description TEXT,
        duration INT,
        views INT,
        thumbnail TEXT,
        download TEXT
    );
    INSERT INTO videos_new SELECT
        id,
        published,
        author_id,
        title,
        description,
        duration,
        NULL,
        thumbnail,
        download
    FROM videos;
    DROP TABLE videos;
    ALTER TABLE videos_new RENAME TO videos;
    CREATE INDEX index_video_author ON videos(author_id);
    CREATE INDEX index_video_author_download ON videos(author_id, download);
    CREATE INDEX index_video_id ON videos(id);
    CREATE INDEX index_video_published ON videos(published);
    CREATE INDEX index_video_download ON videos(download);
    PRAGMA user_version = 4;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_4_to_5(data_directory):
    '''
    In this version, the `uploads_playlist` column was added to the channels table.
    '''
    log.info('Upgrading 4 to 5.')

    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    try:
        rows = sql.execute('SELECT id FROM channels').fetchall()
        playlists = {}
        if rows:
            # Imported here so that the other upgrade steps do not require ycdl
            # or Youtube credentials.
            import ycdl
            import youtube_credentials
            youtube = ycdl.ytapi.Youtube(youtube_credentials.get_youtube_key())

            for (channel_id,) in rows:
                try:
                    uploads_playlist = youtube.get_user_uploads_playlist_id(channel_id)
                except ycdl.ytapi.ChannelNotFound:
                    continue
                log.info('%s has playlist %s.', channel_id, uploads_playlist)
                playlists[channel_id] = uploads_playlist

        sql.executescript('''
        PRAGMA foreign_keys = off;
        BEGIN IMMEDIATE;
        CREATE TABLE channels_new(
            id TEXT,
            name TEXT,
            uploads_playlist TEXT,
            directory TEXT COLLATE NOCASE,
            automark TEXT
        );
        INSERT INTO channels_new SELECT
            id,
            name,
            NULL,
            directory,
            automark
        FROM channels;
        DROP TABLE channels;
        ALTER TABLE channels_new RENAME TO channels;
        CREATE INDEX index_channel_id ON channels(id);
        CREATE INDEX IF NOT EXISTS index_video_download_published ON videos(download, published);
        ''')

        for (channel_id, uploads_playlist) in playlists.items():
            sql.execute(
                'UPDATE channels SET uploads_playlist = ? WHERE id = ?',
                [uploads_playlist, channel_id]
            )

        sql.executescript('''
        PRAGMA user_version = 5;
        COMMIT;
        PRAGMA foreign_keys = on;
        ''')
    finally:
        sql.close()

@register
def upgrade_5_to_6(data_directory):
    '''
    In this version, the `directory` column of the channels table was renamed
    to `download_directory` to be in line with the default config's name for
    the same value, and the `queuefile_extension` column was added.
    '''
    log.info('Upgrading 5 to 6.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE TABLE channels_new(
        id TEXT,
        name TEXT,
        uploads_playlist TEXT,
        download_directory TEXT COLLATE NOCASE,
        queuefile_extension TEXT COLLATE NOCASE,
        automark TEXT
    );
    INSERT INTO channels_new SELECT
        id,
        name,
        uploads_playlist,
        directory,
        NULL,
        automark
    FROM channels;
    DROP TABLE channels;
    ALTER TABLE channels_new RENAME TO channels;
    CREATE INDEX index_channel_id ON channels(id);
    PRAGMA user_version = 6;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_6_to_7(data_directory):
    '''
    In this version, the `download` column of the videos table was renamed to
    `state`. The vocabulary throughout the rest of the program had already
    evolved and the database column was behind the times.
    '''
    log.info('Upgrading 6 to 7.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    ALTER TABLE videos RENAME COLUMN download TO state;
    DROP INDEX IF EXISTS index_video_author_download;
    DROP INDEX IF EXISTS index_video_download;
    DROP INDEX IF EXISTS index_video_download_published;
    CREATE INDEX index_video_author_state ON videos(author_id, state);
    CREATE INDEX index_video_state ON videos(state);
    CREATE INDEX index_video_state_published ON videos(state, published);
    PRAGMA user_version = 7;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_7_to_8(data_directory):
    '''
    In this version, indexes were optimized by adding indexes that satisfy the
    major use cases, and deleting indexes that are redundant in the presence of
    another multi-column index.
    '''
    log.info('Upgrading 7 to 8.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE INDEX index_video_author_published ON videos(author_id, published);
    CREATE INDEX index_video_author_state_published ON videos(author_id, state, published);
    DROP INDEX IF EXISTS index_video_author;
    DROP INDEX IF EXISTS index_video_author_state;
    DROP INDEX IF EXISTS index_video_state;
    PRAGMA user_version = 8;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_8_to_9(data_directory):
    '''
    In this version, the `live_broadcast` column was added to the videos table.
    '''
    log.info('Upgrading 8 to 9.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE TABLE videos_new(
        id TEXT,
        published INT,
        author_id TEXT,
        title TEXT,
        description TEXT,
        duration INT,
        views INT,
        thumbnail TEXT,
        live_broadcast TEXT,
        state TEXT
    );
    INSERT INTO videos_new SELECT
        id,
        published,
        author_id,
        title,
        description,
        duration,
        views,
        thumbnail,
        NULL,
        state
    FROM videos;
    DROP TABLE videos;
    ALTER TABLE videos_new RENAME TO videos;
    CREATE INDEX index_video_author_published ON videos(author_id, published);
    CREATE INDEX index_video_author_state_published ON videos(author_id, state, published);
    CREATE INDEX index_video_id ON videos(id);
    CREATE INDEX index_video_published ON videos(published);
    CREATE INDEX index_video_state_published ON videos(state, published);
    PRAGMA user_version = 9;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_9_to_10(data_directory):
    '''
    In this version, the `autorefresh` column was added to the channels table.
    '''
    log.info('Upgrading 9 to 10.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    ALTER TABLE channels ADD COLUMN autorefresh INT;
    PRAGMA user_version = 10;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_10_to_11(data_directory):
    '''
    In this version, the `last_refresh` column was added to the channels table.
    '''
    log.info('Upgrading 10 to 11.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    ALTER TABLE channels ADD COLUMN last_refresh INT;
    PRAGMA user_version = 11;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

@register
def upgrade_11_to_12(data_directory):
    '''
    In this version, the `ignore_shorts` column was added to the channels table
    and `is_shorts` was added to the videos table.
    '''
    log.info('Upgrading 11 to 12.')
    sql = sqlite3.connect(data_directory.with_child('ycdl.db'), autocommit=True)
    sql.executescript('''
    PRAGMA foreign_keys = off;
    BEGIN IMMEDIATE;
    CREATE TABLE channels_new(
        id TEXT,
        name TEXT,
        uploads_playlist TEXT,
        download_directory TEXT COLLATE NOCASE,
        queuefile_extension TEXT COLLATE NOCASE,
        automark TEXT,
        autorefresh INT,
        last_refresh INT,
        ignore_shorts INT NOT NULL
    );
    INSERT INTO channels_new SELECT
        id,
        name,
        uploads_playlist,
        download_directory,
        queuefile_extension,
        automark,
        autorefresh,
        last_refresh,
        1
    FROM channels;
    DROP TABLE channels;
    ALTER TABLE channels_new RENAME TO channels;
    CREATE INDEX index_channel_id ON channels(id);
    ALTER TABLE videos ADD COLUMN is_shorts INT;
    PRAGMA user_version = 12;
    COMMIT;
    PRAGMA foreign_keys = on;
    ''')
    sql.close()

def upgrade_all(data_directory):
    '''
    Given the directory containing a ycdl database, apply all of the
    needed upgrade_x_to_y functions in order.
    '''
    data_directory = pathclass.Path(data_directory)
    db_file = data_directory.with_child('ycdl.db')
    db_file.assert_is_file()
    sql = sqlite3.connect(db_file, autocommit=True)
    current_version = int(sql.execute('PRAGMA user_version').fetchone()[0])

    try:
        for upgrade_function in upgrade_functions:
            (from_version, to_version) = re.search(r'upgrade_(\d+)_to_(\d+)', upgrade_function.__name__).groups()
            (from_version, to_version) = (int(from_version), int(to_version))
            if from_version < current_version:
                continue
            sqlhelpers.assert_user_version(sql, from_version)
            upgrade_function(data_directory)
            sqlhelpers.assert_user_version(sql, to_version)
            current_version = to_version
    finally:
        sql.close()
    log.info(f'Upgrades finished at version {current_version}.')

def upgrade_all_argparse(args):
    upgrade_all(data_directory=args.data_directory)
    return 0

@vlogging.main_decorator(log=log)
def main(argv):
    parser = argparse.ArgumentParser()

    parser.add_argument('data_directory')
    parser.set_defaults(func=upgrade_all_argparse)

    args = parser.parse_args(argv)
    return args.func(args)

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
