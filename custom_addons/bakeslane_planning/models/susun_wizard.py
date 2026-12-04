from datetime import timedelta

from odoo import api, fields, models

from ..services import calc_plan as calc
from ..services.common import hari_ini_lokal
from ..services.plan import proporsi_berlaku_domain


class SusunWizard(models.TransientModel):
    _name = 'bakeslane.planning.susun.wizard'
    _description = 'Susun Rencana Produksi'

    tanggal_target = fields.Date(string='Tanggal Produksi', required=True,
                                 default=lambda s: hari_ini_lokal() + timedelta(days=1))
    ringkasan = fields.Text(string='Data yang Dipakai', compute='_compute_ringkasan')

    @api.depends('tanggal_target')
    def _compute_ringkasan(self):
        for w in self:
            if not w.tanggal_target:
                w.ringkasan = False
                continue
            env = self.env(su=True)
            tanggal = w.tanggal_target
            ramalan = {}
            for r in env['bakeslane.ramalan'].search([
                    ('tanggal_target', '=', tanggal), ('status_proses', '=', 'diterbitkan'), ('jenis', '=', 'dasar')],
                    order='diterbitkan_pada desc, dibuat_pada desc, id desc'):
                ramalan.setdefault(r.kelompok_id, r)
            proporsi = env['bakeslane.proporsi.produk'].search(proporsi_berlaku_domain(tanggal))
            baris = []
            for grup in sorted(set(proporsi.kelompok_id) | set(ramalan), key=lambda g: g.kode or ''):
                nilai = proporsi.filtered(lambda p: p.kelompok_id == grup).mapped('proporsi')
                ram = ramalan.get(grup)
                teks_ramalan = (f'ramalan {ram.nilai_ramalan:g} ({ram.status})' if ram
                                else 'ramalan belum diterbitkan')
                teks_proporsi = (f'proporsi {calc.total_proporsi(nilai):.2f}%' if nilai
                                 else 'proporsi belum disetujui')
                if nilai and not calc.proporsi_lengkap(nilai):
                    teks_proporsi += ' (harus 100%)'
                baris.append(f'{grup.nama}: {teks_ramalan}, {teks_proporsi}')
            w.ringkasan = '\n'.join(baris) or 'Belum ada ramalan diterbitkan maupun proporsi disetujui.'

    def action_susun(self):
        self.ensure_one()
        rencana = self.env['bakeslane.service.planning'].susun_usulan(self.tanggal_target)
        return {
            'type': 'ir.actions.act_window', 'name': 'Rencana Produksi', 'res_model': 'bakeslane.rencana.produksi',
            'res_id': rencana.id, 'view_mode': 'form', 'target': 'current',
        }
