import os
import click
from app import create_app, db
from app.models import User, Country, Continent  # noqa: F401
from app.data_updater import update_all_data, init_continents
from config import get_config

app = create_app(get_config())


@app.cli.command('init-db')
def init_db_command():
    """Creates database tables and initializes continents."""
    with app.app_context():
        db.create_all()
        init_continents()
        click.echo('Initialized the database and continents.')


@app.cli.command('update-data')
@click.option(
    '--source',
    type=click.Choice(['all', 'countries', 'worldbank', 'hdi', 'curated'], case_sensitive=False),
    default='all',
    help='Which authoritative data source(s) to refresh.',
)
def update_data_command(source):
    """Updates geography data from official authoritative sources."""
    with app.app_context():
        click.echo(f'Starting data update (source={source})...')
        ok = update_all_data(source=source)
        if ok:
            click.echo('Data update complete.')
        else:
            click.echo('Data update finished with warnings/errors. Check logs.', err=True)


if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG') == '1'
    app.run(debug=debug_mode)
