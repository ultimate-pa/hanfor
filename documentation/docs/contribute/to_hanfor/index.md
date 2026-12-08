toc_depth: 1

# To Hanfor

In this guide we are going to talk about required tools to install in order to set up a development environment for Hanfor.

However, to contribute, you know the drill, 
head over to [Hanfor's Git repository](https://github.com/ultimate-pa/hanfor) and fork it, then work in your changes and PR.

## Environment Setup

_Hanfor_ is a web based tool running on JavaScript on the client side and python on the server side.

### Backend

Prepare the python environment as described in the [installation guide](../../installation/installation.md#install-dependencies).

Additionally install the development requirements

```sh
pip install -r requirements-dev.txt
```

The frontend tests (`tests/test_frontend`) run in a browser controlled by [Playwright](https://playwright.dev/python/).
pip only installs the Python package; download the browser with the following command, and again after each update of
`pytest-playwright`, as every Playwright version needs its own browser build.

```sh
python -m playwright install chromium
```

We use [python black](https://black.readthedocs.io/en/stable/) with the settings defined in `hanfor/pyproject.toml`.

### Frontend

To prepare the client side JavaScript code development (and also some static assets),
the JavaScript based module bundler [webpack](https://webpack.js.org/) is needed. 
Note, that _webpack_ has to be executed after changing in the frontend.

- Install [Node.js](https://nodejs.org/en/) on your machine (in order to be able to execute JavaScript code).
- Run the package manager [npm](https://www.npmjs.com/) (part of the _Node.js_ installation) to install webpack.
- Install all packages with the pinned version (version contained in `package-lock.json`)
```sh
cd static
npm ci
```

#### Managing frontend dependencies

Only use the following commands if you intend to change the dependencies.
They update the `package-lock.json`, which has to be committed together with `package.json`.

| Task | Command |
|---|---|
| Add a library that ends up in the browser bundle | `npm install <package>` |
| Add a build tool (loader, plugin, ...) | `npm install --save-dev <package>` |
| Remove a package | `npm uninstall <package>` |
| Update all packages within the version ranges of `package.json` | `npm update` |
| Sync `package-lock.json` after editing `package.json` by hand | `npm install` |

Major version upgrades are not done by `npm update`; change the version range in `package.json`
and run `npm install` instead.

## Build and Run

The frontend of _Hanfor_ has to be built before deploying.

### Frontend

To build the frontend change your path to the ``static`` folder, and execute _webpack_ as follows

```sh
cd static
npm run build
```

If you want to debug JavaScript code in your browser, build the frontend unminified instead. Every module then appears
as a file of its own in the developer tools of the browser. `npm run watch` builds the same way and rebuilds whenever a
file changes.

```sh
npm run dev-build
```

Each build empties `static/dist/` first, so run `npm run build` again before deploying, after a development build. The
folder is not under version control.

All stylesheets end up in a single file, `static/dist/layout_globals.css`, which `templates/layout.html` links on every
page. Therefore, import CSS/SCSS files (also those of plugins that only some pages use) in `static/js/layout-globals.js`,
not in the JavaScript of a single page: the build fails if any other entry emits CSS, because no page would link it.
Keep `app.css` the last import there, so that it can override the styles of the plugins.



### Backend

Launch a Hanfor session as explained in the [installation guide](../../installation/installation.md#launch-a-hanfor-session).


## Analysis Connector

To start analyses directly from the web frontend, Hanfor has the option to connect to an existing Ultimate-PA server 
instance via its web api. For the use of Ultimate-PA a toolchain and user-settings are required. For simplification a
toolchain and a set of user settings are combined to a configuration witch can be selected at the frontend. All 
configurations addressing the analysis and Ultimate-PA can be set in `/hanfor/configuration/ultimate_config.py`.

### Toolchains

In the ultimate_config file the folder for the toolchain xml files can be set with `ULTIMATE_TOOLCHAIN_FOLDER`. If this 
variable is '' the default folder is uses (`configuration/ultimate/toolchains`).

### User Settings

In the ultimate_config file the folder for the user_setting json files can be set with `ULTIMATE_USER_SETTINGS_FOLDER`. 
If this variable is '' the default folder is uses (`configuration/ultimate/user_settings`).

When using Ultimate-PA locally the user settings are saved in an `.epf` file. For the web api these user settings have 
to be in a json format. To convert the `.epf` file to a `.json` file the `settings-epf-to-json.py` can be used. It is 
located in `/hanfor/ultimate`. Usage: `python3 settings-epf-to-json.py <epf-file> [json-file]` if `[json-file]` is not
provided the `.json` file will be named like the `.epf` file (e.g. `name.epf -> name.json`).

### Configurations

When starting an analysis an Ultimate-PA configuration can be chosen. These configurations are set in the 
ultimate-config file. Each configuration consists of a toolchain and user-settings. To add a new configuration add a
new key, representing the displayed name, to the `ULTIMATE_CONFIGURATIONS` dict, like shown below. The values of the 
`toolchain` and the `user_settings` key are the file_names of the corresponding files without the file ending. 

```python
ULTIMATE_CONFIGURATIONS = {
    'Standard': {'toolchain': 'ReqCheck', 'user_settings': 'ReqCheck-non-lin'},
    'Standard 2': {'toolchain': 'ReqCheck', 'user_settings': 'ReqCheck-non-lin'}
}
```
