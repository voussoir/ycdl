'''
This file is the launcher for local / development use.
'''
import argparse
import os
import sys
import werkzeug.serving
werkzeug.serving._log_add_style = False

from voussoirkit import betterhelp
from voussoirkit import flasktools
from voussoirkit import operatornotify
from voussoirkit import pathclass
from voussoirkit import vlogging

log = vlogging.getLogger(__name__, 'ycdl_flask_dev')

import ycdl
import backend

site = backend.site
site.debug = True

####################################################################################################

site = backend.site

def ycdl_flask_launch(
        *,
        localhost_only,
        port,
        refresh_rate,
    ):
    if localhost_only:
        log.info('Setting localhost_only=True')
        site.localhost_only = True

    try:
        backend.common.init_ycdldb()
    except ycdl.exceptions.NoClosestYCDLDB as exc:
        log.error(exc.error_message)
        log.error('Try `ycdl_cli.py init` to create the database.')
        return 1

    message = f'Starting server on port {port}, pid={os.getpid()}.'
    log.info(message)

    backend.common.start_background_threads(
        refresh_rate=refresh_rate,
        shorts_rate=300,
    )

    try:
        site.run(
            host='0.0.0.0',
            port=port,
            threaded=True,
            debug=True,
            use_reloader=False,
            request_handler=flasktools.MyWSGIRequestHandler,
        )
        backend.common.ycdldb.close()
        return 0
    except KeyboardInterrupt:
        log.info('Goodbye')

    backend.common.ycdldb.close()
    return 0

def ycdl_flask_launch_argparse(args):
    return ycdl_flask_launch(
        localhost_only=args.localhost_only,
        port=args.port,
        refresh_rate=args.refresh_rate,
    )

@operatornotify.main_decorator(subject='YCDL', notify_every_line=True)
@vlogging.main_decorator(log=log)
def main(argv):
    parser = argparse.ArgumentParser(
        description='''
        This file is the launcher for local / development use.
        ''',
    )
    parser.add_argument(
        'port',
        nargs='?',
        type=int,
        default=5000,
        help='''
        Port number on which to run the server.
        ''',
    )
    parser.add_argument(
        '--localhost_only',
        '--localhost-only',
        action='store_true',
        help='''
        If this flag is passed, only localhost will be able to access the server.
        Other users on the LAN will be blocked.
        ''',
    )
    parser.add_argument(
        '--refresh_rate',
        '--refresh-rate',
        type=int,
        default=None,
        help='''
        Starts a background thread that refreshes all channels once every X seconds.
        ''',
    )
    parser.set_defaults(func=ycdl_flask_launch_argparse)

    return betterhelp.go(parser, argv)

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
