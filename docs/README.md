# Documentation

The one place to start: every document in this repository is listed here.

## What do you want to do?

| I want to... | Read |
|---|---|
| know what this repository is | [README of the repository](../README.md) |
| install the platform on new machines | [Memo, "Once: install the platform"](workshop-organiser-memo.md#once-install-the-platform) |
| **give a workshop** | [Memo: prepare a workshop](workshop-organiser-memo.md) |
| give an exam and issue badges | [Exam memo](exam-memo.md) |
| review an exam that could not be graded automatically | [Exam memo, "Review by hand"](exam-memo.md#review-by-hand) |
| back up passwords and settings, or restart after a crash | [Memo, "After a crash"](workshop-organiser-memo.md#after-a-crash-restore-the-private-files) |
| clean up after a workshop | [Memo, "After the workshop"](workshop-organiser-memo.md#after-the-workshop) |
| find out why something does not work | [Operations and validation](operations-and-validation.md) |
| see which workshops are ready | [Workshop assets](../workshop_assets/README.md) |

## Organisers

| Document | What is in it |
|---|---|
| [Memo: prepare a workshop](workshop-organiser-memo.md) | All steps in order, from installation to switching the machines off |
| [Workshop organiser guide](workshop-organiser.md) | Background and details of the organiser menu: accounts, publishing, reset |
| [Exam memo](exam-memo.md) | Make, give, grade and review an exam, and issue badges |
| [Assessment authoring and grading](../scripts/workshops/assessment/GRADING_GUIDE.md) | Details of question lists, answer models and the grading script |
| [Badge client](../ninja-badge-client/README.md) | Settings and use of BADGES.ninja and the thank-you emails |

## Administrators

| Document | What is in it |
|---|---|
| [Infrastructure deployment](infrastructure-deployment.md) | Install and configure the platform: setup wizard, login, certificates, storage |
| [Operations and validation](operations-and-validation.md) | Health checks, tests and finding the cause of a problem |
| [Architecture](architecture.md) | The parts of the platform and how they work together |

## Workshops

Start with [Workshop assets](../workshop_assets/README.md): the status of every
workshop, where its files are and how they reach the participants.

### Introduction to AI

| Document | What is in it |
|---|---|
| Module 2: [Beginner](../workshop_assets/introduction-to-ai/module2-foundations-of-ml/beginner/00_START_HERE.md), [Advanced](../workshop_assets/introduction-to-ai/module2-foundations-of-ml/advanced/00_START_HERE.md), [Solutions](../workshop_assets/introduction-to-ai/module2-foundations-of-ml/solutions/00_START_HERE.md) | Start pages for participants |
| Module 3: [Beginner](../workshop_assets/introduction-to-ai/module3-deep-learning/beginner/00_START_HERE.md), [Advanced](../workshop_assets/introduction-to-ai/module3-deep-learning/advanced/00_START_HERE.md), [Solutions](../workshop_assets/introduction-to-ai/module3-deep-learning/solutions/00_START_HERE.md) | Start pages for participants |

Module 1 has only a notebook.

### Federated Learning

| Document | What is in it |
|---|---|
| [Federated-learning application](federated-learning-application.md) | How the workshop works |
| [Workshop data](../data/README.md) | The dataset and how it is divided over the groups |
| Start pages: [Beginner](../workshop_assets/federated-learning/beginner/00_START_HERE.md), [Advanced](../workshop_assets/federated-learning/advanced/00_START_HERE.md) | For participants |
| [Runtime](../workshop_assets/federated-learning/runtime/README.md), [client](../workshop_assets/federated-learning/runtime/client/README.md) | The Flower application |

### Cloud Computing SOA

| Document | What is in it |
|---|---|
| Module 1: [Overview](../workshop_assets/cloud-computing-soa/module1-rest-api/README.md), [Beginner](../workshop_assets/cloud-computing-soa/module1-rest-api/beginner/upstream-participants-guide.md), [Intermediate](../workshop_assets/cloud-computing-soa/module1-rest-api/intermediate/upstream-participants-guide.md), [Advanced](../workshop_assets/cloud-computing-soa/module1-rest-api/advanced/README.md), [Source](../workshop_assets/cloud-computing-soa/module1-rest-api/SOURCE.md) | REST API |
| Module 2: [Overview](../workshop_assets/cloud-computing-soa/module2-microservices/README.md), [Beginner](../workshop_assets/cloud-computing-soa/module2-microservices/beginner/upstream-participants-guide.md), [Intermediate](../workshop_assets/cloud-computing-soa/module2-microservices/intermediate/upstream-participants-guide.md), [Advanced](../workshop_assets/cloud-computing-soa/module2-microservices/advanced/README.md), [Source](../workshop_assets/cloud-computing-soa/module2-microservices/SOURCE.md) | Microservices and JWT |
| Module 3: [Beginner](../workshop_assets/cloud-computing-soa/module3-containerization-orchestration/beginner/README.md), [Intermediate](../workshop_assets/cloud-computing-soa/module3-containerization-orchestration/intermediate/README.md), [Advanced](../workshop_assets/cloud-computing-soa/module3-containerization-orchestration/advanced/README.md), [Advanced: Kubernetes files](../workshop_assets/cloud-computing-soa/module3-containerization-orchestration/advanced/k8s/README.md) | Containers and Kubernetes |
| [Module 3 troubleshooting](cloud-soa-module3-troubleshooting.md) | Storage and network problems |
| Module 5: [Overview](../workshop_assets/cloud-computing-soa/module5-openfaas/README.md), [Source](../workshop_assets/cloud-computing-soa/module5-openfaas/SOURCE.md) | OpenFaaS; cannot be published yet |
| [Assignment 1](<Assignment 1.md>), [Assignment 2](<Assignment 2.md>), [Assignment 3](<Assignment 3.md>) | The assignments of the Advanced tracks |
| [Errata](assignments-errata.md) | Known mistakes in the assignments and the Kubernetes tutorial |
| Kubernetes setup: [corrected version for students](k8s-setup-commands-updated.md), [original text](k8s-setup-commands.md) | Install a Kubernetes cluster by hand |
| TA audit: [Use](../workshop_assets/cloud-computing-soa/ta-audit/README.md), [Checks](../workshop_assets/cloud-computing-soa/ta-audit/CHECKS.md) | Check students' work for Assignments 1-3 |

### Big Data: Spark and Livy

| Document | What is in it |
|---|---|
| [Scope and requirements](spark-scope-and-requirements.md) | What the workshop can and cannot do |
| [Participant workspace](../workshop_assets/big-data/spark/beginner/README.md) | Overview of the participant's files |
| [Participant instructions](../workshop_assets/big-data/spark/beginner/participants-instructions.md) | The activities |
| [Step 1: direct submission](../workshop_assets/big-data/spark/beginner/STEP1-DIRECT-SUBMISSION.md) | Run the first Spark program |
| [Slides (PDF)](../workshop_assets/big-data/spark/beginner/docs/spark-DA.pdf) | Teaching material |
| [Troubleshooting login and SSH](Troubleshooting_Spark_Credentials_SSH_Auth.md) | A participant cannot reach the Spark container |

### HPC: OpenMP and MPI

| Document | What is in it |
|---|---|
| [Overview](../workshop_assets/hpc/README.md) | Start page for participants |
| [OpenMP](../workshop_assets/hpc/OpenMP/README.md), [MPI](../workshop_assets/hpc/MPI/README.md) | The exercises; each folder under `exercises/` has its own `problem.md` and `solution.md` |
| [Reset](../scripts/workshops/hpc/RESET.md) | What the HPC reset removes |
| [Provenance](../workshop_assets/hpc/PROVENANCE.md), [MPI adaptations](../workshop_assets/hpc/MPI/ADAPTATION.md) | Where the material comes from and what was changed |

## Archive

Old reports, kept for reference. **Do not follow their instructions.**

- [Cloud Module 3 validation](archive/cloud-soa-module3-validation.md)
- [Standalone Spark Docker tutorial](archive/spark-standalone-docker-tutorial.md)
- [Review of the Spark slides](archive/spark-teaching-material-review.md)
- [Spark workshop, phase 1](archive/spark-workshop-phase1.md)
