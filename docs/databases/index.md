---
level: Senior
priority: critical
summary: SQL and database engineering for backend engineers, SQL that interviews test, window functions and CTEs, schema design, indexing, query plans, transactions, isolation and MVCC, locking, PostgreSQL and MySQL InnoDB internals, scaling and operations, with every MySQL behaviour verified on a real server.
objectives:
  - Write correct, efficient SQL and read query plans
  - Explain isolation, MVCC and locking as PostgreSQL and MySQL implement them
  - Operate relational databases at scale without surprises
related: [hld/06-databases/index.md, hld/00-foundations/06-storage-engines/index.md, hld/00-foundations/11-transactions/index.md]
refs: [pg-index, mysql-innodb, use-the-index-luke]
---
# SQL and Database Engineering

The [High-Level Design course](../hld/06-databases/index.md) explains databases from the outside: storage engines, replication and sharding, choosing a database. This course is the **practitioner's** view: the SQL you write, the indexes and plans that make it fast, and what PostgreSQL and MySQL actually do when two transactions touch the same rows.

How the examples were checked:

- **MySQL behaviour was observed on a real server.** Every `EXPLAIN`, every query result and every concurrency experiment shown for MySQL comes from MySQL 9.3 with InnoDB, using two real sessions where concurrency matters.
- **PostgreSQL behaviour comes from its official documentation**, for the current release (PostgreSQL 19, November 2026), and the text says so where the two databases differ.
- **Internals are modelled in Java.** B-tree height, join algorithms, MVCC visibility and pool sizing each have a small runnable program, checked on every build.

```mermaid
flowchart TD
    S["01 SQL that interviews test"] --> W["02 window functions and CTEs"]
    W --> D["03 schema design"]
    D --> I["04 indexing in practice"]
    I --> P["05 query plans and optimisation"]
    P --> T["06 transactions, isolation, MVCC"]
    T --> L["07 locking and concurrency control"]
    L --> PG["08 PostgreSQL internals"]
    PG --> MY["09 MySQL InnoDB internals"]
    MY --> O["10 scaling and operations"]
    O --> Q["11 SQL interview questions"]
```

## Where to start

| Your goal | Route |
|---|---|
| **SQL round coming up** | [SQL fundamentals](01-sql-fundamentals-that-interviews-test.md) → [Window functions](02-window-functions-and-ctes.md) → [SQL interview questions](11-sql-interview-questions.md) |
| **Slow queries in production** | [Indexing](04-indexing-in-practice.md) → [Query plans](05-query-plans-and-optimisation.md) → [Scaling and operations](10-scaling-and-operations.md) |
| **Concurrency bugs, deadlocks, lost updates** | [Isolation and MVCC](06-transactions-isolation-and-mvcc.md) → [Locking](07-locking-and-concurrency-control.md) |
| **Day before the interview** | [Databases revision sheet](../quick-revision/databases/databases.md) |

## The sample data

Most query lessons use this small company dataset, so you can reproduce every result:

```sql
CREATE TABLE departments (id INT PRIMARY KEY, name VARCHAR(40) NOT NULL);
CREATE TABLE employees (id INT PRIMARY KEY, name VARCHAR(40) NOT NULL, dept_id INT NULL, manager_id INT NULL,
                        salary INT NOT NULL, hired DATE NOT NULL);
CREATE TABLE orders (id INT PRIMARY KEY, customer VARCHAR(20) NOT NULL, amount DECIMAL(10,2) NOT NULL, ordered_on DATE NOT NULL);
CREATE TABLE logins (user_name VARCHAR(20) NOT NULL, login_day DATE NOT NULL, PRIMARY KEY (user_name, login_day));

INSERT INTO departments VALUES (1,'Engineering'),(2,'Sales'),(3,'Support'),(4,'Legal');
INSERT INTO employees VALUES
 (1,'Asha',1,NULL,250000,'2015-03-01'),(2,'Ben',1,1,180000,'2018-06-15'),(3,'Chen',1,1,180000,'2019-01-10'),
 (4,'Dina',1,6,120000,'2021-09-01'),(5,'Eli',2,1,150000,'2017-02-20'),(6,'Fay',2,5,95000,'2022-04-04'),
 (7,'Gus',2,5,95000,'2023-07-30'),(8,'Hana',3,1,90000,'2020-11-11'),(9,'Ivo',NULL,1,70000,'2024-01-15');
INSERT INTO orders VALUES
 (1,'acme',120.00,'2026-01-03'),(2,'globex',80.00,'2026-01-03'),(3,'acme',200.00,'2026-01-05'),
 (4,'acme',50.00,'2026-01-09'),(5,'globex',300.00,'2026-01-10'),(6,'initech',40.00,'2026-01-10'),(7,'acme',75.00,'2026-01-12');
INSERT INTO logins VALUES ('ana','2026-03-01'),('ana','2026-03-02'),('ana','2026-03-03'),('ana','2026-03-05'),('ana','2026-03-06'),
 ('raj','2026-03-02'),('raj','2026-03-04'),('raj','2026-03-05'),('raj','2026-03-06'),('raj','2026-03-07');
```

Note the traps built in: Ivo has **no department** (`NULL`), Legal has **no employees**, and two pairs of employees share a salary.

## Topic map

<!-- topic-map -->
