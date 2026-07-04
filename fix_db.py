#!/usr/bin/env python
# -*- coding: utf-8 -*-

from __future__ import print_function
from ftplib import FTP
import sqlite3
import appinfo
import io
import os
import re
import datetime
from sfo.sfo import SfoFile as SfoFile
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("PS4_IP", help="PS4 ftp ip address")
parser.add_argument('--fw', default="6.72",
                     help='kept for compatibility, no longer changes the INSERT layout '
                          '(the script now reads the real table schema instead)')
parser.add_argument('--port', default="2121", help='PS4 FTP Port Number')
args = parser.parse_args()
app_db = "tmp/app.db"
PS4_IP = args.PS4_IP

port = int(args.port)

if not os.path.exists('tmp'):
        os.makedirs('tmp')


class CUSA:
        sfo = None
        size = 10000000
        is_usable = False


info = {}
files = []


def sort_files(file):
        if re.search("^[A-Z]", file[-9]):
                files.append("'%s'" % file[-9:])


def get_game_info_by_id(GameID):
        if GameID not in info:
                info[GameID] = CUSA()

                try:
                        buffer = io.BytesIO()
                        ftp.cwd('/system_data/priv/appmeta/%s/' % GameID)
                        ftp.retrbinary("RETR param.sfo", buffer.write)
                        buffer.seek(0)
                        sfo = SfoFile.from_reader(buffer)
                        info[GameID].sfo = sfo
                        info[GameID].size = ftp.size("/user/app/%s/app.pkg" % GameID)
                        info[GameID].is_usable = True
                except Exception as e:
                        print("Error processing %s, ignorining..." % GameID)
                        print("type error: " + str(e))

        return info[GameID]


def now_str():
        return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def build_known_values(cusa):
        """
        Values we actually know how to fill in, keyed by the REAL column
        name used in tbl_appbrowse_*. Anything not listed here will be
        inserted as NULL automatically, whatever the table's column count is.
        """
        ts = now_str()
        title_id = cusa.sfo['TITLE_ID']
        return {
                'titleId': title_id,
                'contentId': cusa.sfo['CONTENT_ID'],
                'titleName': cusa.sfo['TITLE'],
                'metaDataPath': '/user/appmeta/%s' % title_id,
                'lastAccessTime': ts,
                'contentStatus': 0,
                'onDisc': 0,
                'parentalLevel': 5,
                'visible': 1,
                'sortPriority': 100,
                'pathInfo': 0,
                'lastAccessIndex': 151,
                'dispLocation': 5,
                'canRemove': 1,
                'category': 'gd',
                'contentType': 0,
                'pathInfo2': 0,
                'presentBoxStatus': 0,
                'entitlement': 0,
                'contentSize': cusa.size,
                'lastUpdateTime': ts,
                'installDate': ts,
                'platform': 0,
                'uiCategory': 'game',
                'disableLiveDetail': 0,
                'linkType': 0,
                'folderType': 0,
                'freePsPlusContent': 0,
                'entitlementActiveFlag': 0,
                'sizeOtherHdd': 0,
                'entitlementHidden': 0,
                'preorderPlaceholderFlag': 0,
                'entitlementStatusServiceType': 0,
                'creationDate': ts,
        }


def build_insert_row(cursor, table, cusa):
        """
        Reads the real column list of `table` and builds an (columns, values)
        pair that always matches the table's actual column count, no matter
        which firmware/DB version produced it.
        """
        cursor.execute("PRAGMA table_info(%s);" % table)
        columns = [row[1] for row in cursor.fetchall()]
        known = build_known_values(cusa)
        values = [known.get(col, None) for col in columns]
        return columns, values


ftp = FTP()
ftp.connect(PS4_IP, port, timeout=30)
ftp.login(user='username', passwd='password')
if len(files) == 0:
        ftp.cwd('/user/app/')
        ftp.dir(sort_files)
        print(files)

ftp.cwd('/system_data/priv/mms/')
lf = open(app_db, "wb")
ftp.retrbinary("RETR app.db", lf.write)
lf.close()

conn = sqlite3.connect(app_db)

cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'tbl_appbrowse_%%';")
tables = cursor.fetchall()

files_joined = "SELECT %s AS titleid " % ' AS titleid UNION SELECT '.join(files)
tbl_appbrowse = []
for tbl in tables:
        tbl_name = tbl[0]
        tbl_appbrowse.append(tbl_name)
        print("Processing table: %s" % tbl_name)
        cursor.execute(
                "SELECT T.titleid FROM (%s) T WHERE T.titleid NOT IN (SELECT titleid FROM %s);"
                % (files_joined, tbl_name)
        )
        list_id = cursor.fetchall()

        rows_to_insert = []
        for tmp_GameID in list_id:
                GameID = tmp_GameID[0].replace("'", "")
                print(" Processing GameID: %s... " % GameID, end='')
                cusa = get_game_info_by_id(GameID)
                if cusa.is_usable:
                        columns, values = build_insert_row(cursor, tbl_name, cusa)
                        rows_to_insert.append(values)
                        print("Completed %d" % cusa.size)
                else:
                        print("Ignoring")

        if len(rows_to_insert) > 0:
                # columns/placeholders come from the same PRAGMA call, so the
                # count always matches the real table, whatever it is.
                cursor.execute("PRAGMA table_info(%s);" % tbl_name)
                columns = [row[1] for row in cursor.fetchall()]
                placeholders = ", ".join(["?"] * len(columns))
                col_list = ", ".join(columns)
                insert_sql = "INSERT INTO %s (%s) VALUES (%s);" % (tbl_name, col_list, placeholders)
                cursor.executemany(insert_sql, rows_to_insert)

print('')
print('')
print('')

print("Processing table: tbl_appinfo")

cursor.execute(
        "SELECT DISTINCT T.titleid FROM (SELECT titleid FROM %s) T WHERE T.titleid NOT IN (SELECT DISTINCT titleid FROM tbl_appinfo);"
        % (" UNION SELECT titleid FROM ".join(tbl_appbrowse))
)
missing_appinfo_cusa_id = cursor.fetchall()
for tmp_cusa_id in missing_appinfo_cusa_id:
        game_id = tmp_cusa_id[0]
        print(" Processing GameID: %s... " % game_id, end='')
        cusa = get_game_info_by_id(game_id)
        if cusa.is_usable:
                sql_items = appinfo.get_pseudo_appinfo(cusa.sfo, cusa.size)
                for key, value in sql_items.items():
                        cursor.execute(
                                "INSERT INTO tbl_appinfo (titleid, key, val) VALUES (?, ?, ?);",
                                [game_id, key, value]
                        )
                print("Completed")
        else:
                print("Skipped")

conn.commit()
conn.close()

ftp.cwd('/system_data/priv/mms/')
file = open(app_db, 'rb')
ftp.storbinary('STOR app.db', file)
file.close()
